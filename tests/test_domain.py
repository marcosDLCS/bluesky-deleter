"""Tests for pure domain models and typed exceptions."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.domain import (
    ALL_RECORD_TYPES,
    AccountSession,
    ApiError,
    AuthError,
    BdelError,
    BlueskyRecord,
    DeletionCriteria,
    DeletionPlan,
    DeletionStats,
    RateLimitError,
    RecordDecision,
    RecordType,
    ValidationError,
)


def _make_record(
    record_type: RecordType = RecordType.POST,
    rkey: str = "3kabcdef12345",
    created_at: datetime | None = None,
) -> BlueskyRecord:
    ts = created_at or datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
    return BlueskyRecord(
        uri=f"at://did:plc:000000000000000000000001/{record_type.collection}/{rkey}",
        cid="bafyreihash000000000000000000000000000000000000000000000001",
        rkey=rkey,
        collection=record_type.collection,
        record_type=record_type,
        created_at=ts,
        text="sample synthetic post",
    )


def test_exception_hierarchy_and_metadata() -> None:
    assert issubclass(AuthError, BdelError)
    assert issubclass(ValidationError, BdelError)
    assert issubclass(ApiError, BdelError)
    assert issubclass(RateLimitError, ApiError)

    api_err = ApiError("server error", status_code=500)
    assert api_err.status_code == 500

    rate_err = RateLimitError("too many requests", retry_after=12.5)
    assert rate_err.status_code == 429
    assert rate_err.retry_after == 12.5


def test_record_type_collection_mapping() -> None:
    assert RecordType.POST.collection == "app.bsky.feed.post"
    assert RecordType.REPLY.collection == "app.bsky.feed.post"
    assert RecordType.REPOST.collection == "app.bsky.feed.repost"
    assert RecordType.LIKE.collection == "app.bsky.feed.like"
    assert len(ALL_RECORD_TYPES) == 4


def test_account_session_redacts_jwts_in_repr() -> None:
    session = AccountSession(
        did="did:plc:000000000000000000000001",
        handle="alice.test.invalid",
        access_jwt="secret-access-token",
        refresh_jwt="secret-refresh-token",
    )
    rendered = repr(session)
    assert "alice.test.invalid" in rendered
    assert "secret-access-token" not in rendered
    assert "secret-refresh-token" not in rendered


def test_bluesky_record_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        BlueskyRecord(
            uri="at://did:plc:000000000000000000000001/app.bsky.feed.post/3k1",
            cid="cid1",
            rkey="3k1",
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=datetime(2026, 1, 1, 10, 0),
        )


def test_deletion_criteria_validation_rules() -> None:
    valid_days = DeletionCriteria(keep_days=90)
    assert valid_days.keep_days == 90
    assert valid_days.keep_pinned is True

    valid_range = DeletionCriteria(
        before=datetime(2026, 6, 1, tzinfo=UTC),
        after=datetime(2026, 1, 1, tzinfo=UTC),
    )
    assert valid_range.before is not None

    with pytest.raises(ValidationError, match="At least one record type"):
        DeletionCriteria(record_types=frozenset(), keep_days=90)

    with pytest.raises(ValidationError, match="at least one date/retention rule"):
        DeletionCriteria()

    with pytest.raises(ValidationError, match="cannot be combined"):
        DeletionCriteria(keep_days=30, before=datetime(2026, 6, 1, tzinfo=UTC))

    with pytest.raises(ValidationError, match="zero or greater"):
        DeletionCriteria(keep_days=-1)

    with pytest.raises(ValidationError, match="timezone-aware"):
        DeletionCriteria(before=datetime(2026, 6, 1))

    with pytest.raises(ValidationError, match="timezone-aware"):
        DeletionCriteria(after=datetime(2026, 1, 1))

    with pytest.raises(ValidationError, match="strictly earlier"):
        DeletionCriteria(
            after=datetime(2026, 6, 1, tzinfo=UTC),
            before=datetime(2026, 6, 1, tzinfo=UTC),
        )


def test_deletion_plan_properties_and_counts() -> None:
    criteria = DeletionCriteria(keep_days=90)
    now = datetime(2026, 12, 5, tzinfo=UTC)
    cutoff = datetime(2026, 9, 6, tzinfo=UTC)

    decisions = (
        RecordDecision(
            record=_make_record(RecordType.POST, "3k1"),
            should_delete=True,
            reason="Older than 90 days",
        ),
        RecordDecision(
            record=_make_record(RecordType.POST, "3k2"),
            should_delete=False,
            reason="Protected: pinned post",
        ),
        RecordDecision(
            record=_make_record(RecordType.LIKE, "3k3"),
            should_delete=True,
            reason="Older than 90 days",
        ),
        RecordDecision(
            record=_make_record(RecordType.REPLY, "3k4"),
            should_delete=False,
            reason="Within retention window",
        ),
    )

    plan = DeletionPlan(criteria=criteria, evaluated_at=now, cutoff=cutoff, decisions=decisions)
    assert plan.total_scanned == 4
    assert len(plan.to_delete) == 2
    assert len(plan.to_keep) == 2
    assert plan.protected_count == 1

    counts = plan.counts_by_type()
    assert counts[RecordType.POST] == (1, 1)
    assert counts[RecordType.REPLY] == (1, 0)
    assert counts[RecordType.REPOST] == (0, 0)
    assert counts[RecordType.LIKE] == (0, 1)

    stats = DeletionStats(
        dry_run=True,
        scanned=4,
        kept=2,
        protected=1,
        targeted=2,
        deleted=0,
        failed=0,
        elapsed_seconds=0.12,
        by_type=counts,
    )
    assert stats.dry_run is True
    assert stats.targeted == 2
