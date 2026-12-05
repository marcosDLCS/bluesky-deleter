"""Tests for the date, retention, and record-type criteria engine."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from src.client import parse_record_timestamp
from src.client.atproto import TID_ALPHABET
from src.criteria import (
    build_deletion_plan,
    parse_record_types,
    parse_utc_date,
)
from src.domain import (
    ALL_RECORD_TYPES,
    BlueskyRecord,
    DeletionCriteria,
    RecordType,
    ValidationError,
)

SYNTHETIC_DID = "did:plc:000000000000000000000001"


def _make_record(
    rkey: str,
    created_at: datetime,
    record_type: RecordType = RecordType.POST,
) -> BlueskyRecord:
    return BlueskyRecord(
        uri=f"at://{SYNTHETIC_DID}/{record_type.collection}/{rkey}",
        cid=f"cid-{rkey}",
        rkey=rkey,
        collection=record_type.collection,
        record_type=record_type,
        created_at=created_at,
        text="sample synthetic text",
    )


def _encode_tid(dt: datetime) -> str:
    us = int(dt.timestamp() * 1_000_000)
    value = us << 10
    chars: list[str] = []
    for _ in range(13):
        chars.append(TID_ALPHABET[value & 0x1F])
        value >>= 5
    return "".join(reversed(chars))


def test_parse_utc_date_and_validation() -> None:
    assert parse_utc_date("2026-06-01") == datetime(2026, 6, 1, 0, 0, tzinfo=UTC)
    assert parse_utc_date("2026-06-01T15:30:00Z") == datetime(2026, 6, 1, 15, 30, tzinfo=UTC)
    assert parse_utc_date("2026-06-01T17:30:00+02:00") == datetime(2026, 6, 1, 15, 30, tzinfo=UTC)

    with pytest.raises(ValidationError, match="cannot be empty"):
        parse_utc_date("   ")
    with pytest.raises(ValidationError, match="Invalid date"):
        parse_utc_date("2026/99/99")


def test_parse_record_types_aliases_and_errors() -> None:
    assert parse_record_types("all") == frozenset(ALL_RECORD_TYPES)
    assert parse_record_types("post, replies, LIKE") == frozenset(
        {RecordType.POST, RecordType.REPLY, RecordType.LIKE}
    )
    assert parse_record_types("repost") == frozenset({RecordType.REPOST})

    with pytest.raises(ValidationError, match="cannot be empty"):
        parse_record_types(" , ")
    with pytest.raises(ValidationError, match="Unknown record type"):
        parse_record_types("posts,bookmarks")


def test_keep_days_90_exact_boundaries_and_zero_days() -> None:
    now = datetime(2026, 12, 5, 12, 0, 0, tzinfo=UTC)
    cutoff = now - timedelta(days=90)

    old_rec = _make_record("3kold", cutoff - timedelta(seconds=1))
    edge_rec = _make_record("3kedge", cutoff)
    new_rec = _make_record("3knew", cutoff + timedelta(seconds=1))

    plan = build_deletion_plan(
        [old_rec, edge_rec, new_rec], DeletionCriteria(keep_days=90), now=now
    )
    assert plan.cutoff == cutoff
    assert [d.record.rkey for d in plan.to_delete] == ["3kold"]
    assert [d.record.rkey for d in plan.to_keep] == ["3kedge", "3knew"]
    assert plan.to_delete[0].reason == "Older than 90 days"
    assert plan.to_keep[0].reason == "Within retention window"

    # keep_days=0 removes everything strictly older than `now`
    zero_plan = build_deletion_plan(
        [_make_record("3k1", now - timedelta(seconds=1)), _make_record("3k2", now)],
        DeletionCriteria(keep_days=0),
        now=now,
    )
    assert [d.record.rkey for d in zero_plan.to_delete] == ["3k1"]
    assert [d.record.rkey for d in zero_plan.to_keep] == ["3k2"]


def test_keep_days_across_leap_year_day() -> None:
    now = datetime(2024, 3, 1, 0, 0, tzinfo=UTC)
    # 2024 is a leap year: 2 days before Mar 1 is Feb 28 (Feb 29 is within 2-day window)
    feb_27 = _make_record("3k27", datetime(2024, 2, 27, 23, 59, tzinfo=UTC))
    feb_28 = _make_record("3k28", datetime(2024, 2, 28, 0, 0, tzinfo=UTC))
    feb_29 = _make_record("3k29", datetime(2024, 2, 29, 12, 0, tzinfo=UTC))

    plan = build_deletion_plan([feb_27, feb_28, feb_29], DeletionCriteria(keep_days=2), now=now)
    assert plan.cutoff == datetime(2024, 2, 28, 0, 0, tzinfo=UTC)
    assert [d.record.rkey for d in plan.to_delete] == ["3k27"]
    assert [d.record.rkey for d in plan.to_keep] == ["3k28", "3k29"]


def test_before_after_ranges_and_contradiction_error() -> None:
    after = datetime(2026, 2, 1, 0, 0, tzinfo=UTC)
    before = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)

    too_early = _make_record("3k1", after - timedelta(seconds=1))
    at_after = _make_record("3k2", after)
    inside = _make_record("3k3", datetime(2026, 3, 15, tzinfo=UTC))
    at_before = _make_record("3k4", before)

    # Half-open [after, before)
    range_plan = build_deletion_plan(
        [too_early, at_after, inside, at_before],
        DeletionCriteria(after=after, before=before),
    )
    assert [d.record.rkey for d in range_plan.to_delete] == ["3k2", "3k3"]
    assert range_plan.to_delete[0].reason == "Within target date range"
    assert range_plan.to_keep[0].reason == "Earlier than lower bound"
    assert range_plan.to_keep[1].reason == "On or after cutoff date"

    # --before only
    before_plan = build_deletion_plan([too_early, at_before], DeletionCriteria(before=before))
    assert [d.record.rkey for d in before_plan.to_delete] == ["3k1"]
    assert before_plan.to_delete[0].reason == "Before cutoff date"

    # --after only
    after_plan = build_deletion_plan([too_early, at_after], DeletionCriteria(after=after))
    assert [d.record.rkey for d in after_plan.to_delete] == ["3k2"]
    assert after_plan.to_delete[0].reason == "On or after lower bound"

    # --keep-days + --after contradicting each other
    now = datetime(2026, 6, 1, 0, 0, tzinfo=UTC)
    with pytest.raises(
        ValidationError, match="strictly earlier than the computed retention cutoff"
    ):
        build_deletion_plan(
            [],
            DeletionCriteria(keep_days=30, after=datetime(2026, 5, 10, 0, 0, tzinfo=UTC)),
            now=now,
        )


def test_non_utc_record_offsets_and_tid_fallback_integration() -> None:
    cutoff = datetime(2026, 6, 1, 0, 0, tzinfo=UTC)
    plus_two = timezone(timedelta(hours=2))
    minus_five = timezone(timedelta(hours=-5))

    # 2026-06-01T01:30:00+02:00 == 2026-05-31T23:30:00Z (before cutoff -> delete)
    offset_before = _make_record("3koff1", datetime(2026, 6, 1, 1, 30, tzinfo=plus_two))
    # 2026-05-31T19:00:00-05:00 == 2026-06-01T00:00:00Z (at cutoff -> keep)
    offset_at = _make_record("3koff2", datetime(2026, 5, 31, 19, 0, tzinfo=minus_five))

    tid_rkey = _encode_tid(datetime(2026, 4, 1, 12, 0, tzinfo=UTC))
    tid_rec = _make_record(tid_rkey, parse_record_timestamp(None, tid_rkey))

    plan = build_deletion_plan(
        [offset_before, offset_at, tid_rec],
        DeletionCriteria(before=cutoff),
    )
    assert [d.record.rkey for d in plan.to_delete] == ["3koff1", tid_rkey]
    assert [d.record.rkey for d in plan.to_keep] == ["3koff2"]


def test_record_type_filtering_and_pinned_protection() -> None:
    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    old_ts = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    pinned_post = _make_record("3kpinned", old_ts, RecordType.POST)
    old_post = _make_record("3kpost", old_ts, RecordType.POST)
    old_reply = _make_record("3kreply", old_ts, RecordType.REPLY)
    old_repost = _make_record("3krepost", old_ts, RecordType.REPOST)
    old_like = _make_record("3klike", old_ts, RecordType.LIKE)
    records = [pinned_post, old_post, old_reply, old_repost, old_like]

    criteria = DeletionCriteria(
        record_types=frozenset({RecordType.POST, RecordType.LIKE}),
        keep_days=90,
        keep_pinned=True,
    )
    plan = build_deletion_plan(records, criteria, now=now, pinned_post_uri=pinned_post.uri)
    assert [d.record.rkey for d in plan.to_delete] == ["3kpost", "3klike"]
    assert plan.protected_count == 1
    assert plan.counts_by_type() == {
        RecordType.POST: (1, 1),
        RecordType.REPLY: (1, 0),
        RecordType.REPOST: (1, 0),
        RecordType.LIKE: (0, 1),
    }

    # Disabling pinned protection allows deleting pinned post
    unpinned_criteria = DeletionCriteria(
        record_types=frozenset({RecordType.POST}),
        keep_days=90,
        keep_pinned=False,
    )
    unpinned_plan = build_deletion_plan(
        [pinned_post], unpinned_criteria, now=now, pinned_post_uri=pinned_post.uri
    )
    assert unpinned_plan.protected_count == 0
    assert [d.record.rkey for d in unpinned_plan.to_delete] == ["3kpinned"]


def test_naive_now_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        build_deletion_plan([], DeletionCriteria(keep_days=90), now=datetime(2026, 12, 5))


def test_text_filters_and_invalid_regex_validation() -> None:
    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    old_ts = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    records = [
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k1",
            cid="c1",
            rkey="3k1",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            text="Daily Status: coffee break",
        ),
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k2",
            cid="c2",
            rkey="3k2",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            text="Daily Status: important announcement #keep",
        ),
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k3",
            cid="c3",
            rkey="3k3",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            text="Random thoughts",
        ),
    ]

    criteria = DeletionCriteria(
        keep_days=90,
        match_text=r"daily\s+status",
        exclude_text="#keep",
    )
    plan = build_deletion_plan(records, criteria, now=now)
    assert [d.record.rkey for d in plan.to_delete] == ["3k1"]
    assert plan.to_keep[0].reason == "Matched excluded text"
    assert plan.to_keep[1].reason == "Text did not match filter"

    with pytest.raises(ValidationError, match="Invalid '--match-text' regex"):
        DeletionCriteria(keep_days=90, match_text="[unclosed")
    with pytest.raises(ValidationError, match="Invalid '--exclude-text' regex"):
        DeletionCriteria(keep_days=90, exclude_text="(unclosed")


def test_max_likes_and_max_deletes_cap() -> None:
    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    old_ts = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    records = [
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k1",
            cid="c1",
            rkey="3k1",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            like_count=2,
        ),
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k2",
            cid="c2",
            rkey="3k2",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            like_count=25,
        ),
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k3",
            cid="c3",
            rkey="3k3",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=old_ts,
            like_count=0,
        ),
    ]

    criteria = DeletionCriteria(keep_days=90, max_likes=5, max_deletes=1)
    plan = build_deletion_plan(records, criteria, now=now)
    assert [d.record.rkey for d in plan.to_delete] == ["3k1"]
    assert plan.to_keep[0].reason == "Likes above threshold (25 > 5)"
    assert plan.to_keep[1].reason == "Skipped: max-deletes cap (1)"

    with pytest.raises(ValidationError, match="max_likes"):
        DeletionCriteria(keep_days=90, max_likes=-1)
    with pytest.raises(ValidationError, match="max_deletes"):
        DeletionCriteria(keep_days=90, max_deletes=0)
