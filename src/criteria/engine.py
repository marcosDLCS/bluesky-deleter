"""Deterministic date, retention, and record-type filtering engine."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from src.domain.exceptions import ValidationError
from src.domain.models import (
    ALL_RECORD_TYPES,
    BlueskyRecord,
    DeletionCriteria,
    DeletionPlan,
    RecordDecision,
    RecordType,
)

_RECORD_TYPE_ALIASES: dict[str, RecordType] = {
    "post": RecordType.POST,
    "posts": RecordType.POST,
    "reply": RecordType.REPLY,
    "replies": RecordType.REPLY,
    "repost": RecordType.REPOST,
    "reposts": RecordType.REPOST,
    "like": RecordType.LIKE,
    "likes": RecordType.LIKE,
}


def parse_utc_date(raw: str) -> datetime:
    """Parse YYYY-MM-DD or ISO-8601 datetime strings into timezone-aware UTC datetimes."""
    candidate = raw.strip()
    if not candidate:
        raise ValidationError("Date value cannot be empty.")

    if candidate.endswith(("Z", "z")):
        candidate = candidate[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid date '{raw}'. Use YYYY-MM-DD or ISO-8601 format (e.g. 2026-06-01)."
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_record_types(raw: str) -> frozenset[RecordType]:
    """Parse a comma-separated list of record types (or 'all') into RecordTypes."""
    tokens = [part.strip().lower() for part in raw.split(",") if part.strip()]
    if not tokens:
        raise ValidationError("Record types cannot be empty.")

    if "all" in tokens:
        return frozenset(ALL_RECORD_TYPES)

    selected: set[RecordType] = set()
    for token in tokens:
        record_type = _RECORD_TYPE_ALIASES.get(token)
        if record_type is None:
            valid = ", ".join(["all", *(rt.value for rt in ALL_RECORD_TYPES)])
            raise ValidationError(f"Unknown record type '{token}'. Valid options: {valid}.")
        selected.add(record_type)

    return frozenset(selected)


def _require_utc(dt: datetime, field_name: str) -> datetime:
    """Validate timezone awareness and normalize a datetime to UTC."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValidationError(f"'{field_name}' must be a timezone-aware UTC datetime.")
    return dt.astimezone(UTC)


def resolve_cutoff(criteria: DeletionCriteria, evaluated_at: datetime) -> datetime | None:
    """Compute the exclusive upper UTC cutoff timestamp from DeletionCriteria."""
    eval_utc = _require_utc(evaluated_at, "evaluated_at")

    cutoff: datetime | None = None
    if criteria.keep_days is not None:
        cutoff = eval_utc - timedelta(days=criteria.keep_days)
    elif criteria.before is not None:
        cutoff = _require_utc(criteria.before, "before")

    if criteria.after is not None and cutoff is not None:
        after_utc = _require_utc(criteria.after, "after")
        if after_utc >= cutoff:
            raise ValidationError(
                "'after' must be strictly earlier than the computed retention cutoff."
            )

    return cutoff


def _compile_optional_regex(pattern: str | None, flag_name: str) -> re.Pattern[str] | None:
    """Compile an optional case-insensitive regex pattern."""
    if pattern is None:
        return None
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise ValidationError(f"Invalid '{flag_name}' regex: {exc}") from exc


def evaluate_record(
    record: BlueskyRecord,
    criteria: DeletionCriteria,
    *,
    cutoff: datetime | None,
    pinned_post_uri: str | None = None,
    match_pattern: re.Pattern[str] | None = None,
    exclude_pattern: re.Pattern[str] | None = None,
) -> RecordDecision:
    """Evaluate a single BlueskyRecord against criteria and safety protections."""
    if record.record_type not in criteria.record_types:
        return RecordDecision(record=record, should_delete=False, reason="Excluded record type")

    if criteria.keep_pinned and pinned_post_uri is not None and record.uri == pinned_post_uri:
        return RecordDecision(record=record, should_delete=False, reason="Protected: pinned post")

    rec_ts = record.created_at.astimezone(UTC)

    if cutoff is not None and rec_ts >= cutoff:
        reason = (
            "Within retention window"
            if criteria.keep_days is not None
            else "On or after cutoff date"
        )
        return RecordDecision(record=record, should_delete=False, reason=reason)

    if criteria.after is not None:
        after_utc = criteria.after.astimezone(UTC)
        if rec_ts < after_utc:
            return RecordDecision(
                record=record,
                should_delete=False,
                reason="Earlier than lower bound",
            )

    active_match = (
        match_pattern
        if match_pattern is not None
        else _compile_optional_regex(criteria.match_text, "--match-text")
    )
    if active_match is not None and not active_match.search(record.text):
        return RecordDecision(
            record=record,
            should_delete=False,
            reason="Text did not match filter",
        )

    active_exclude = (
        exclude_pattern
        if exclude_pattern is not None
        else _compile_optional_regex(criteria.exclude_text, "--exclude-text")
    )
    if active_exclude is not None and active_exclude.search(record.text):
        return RecordDecision(
            record=record,
            should_delete=False,
            reason="Matched excluded text",
        )

    if (
        criteria.max_likes is not None
        and record.record_type in (RecordType.POST, RecordType.REPLY)
        and record.like_count is not None
        and record.like_count > criteria.max_likes
    ):
        return RecordDecision(
            record=record,
            should_delete=False,
            reason=f"Likes above threshold ({record.like_count} > {criteria.max_likes})",
        )

    if criteria.keep_days is not None:
        delete_reason = f"Older than {criteria.keep_days} days"
    elif cutoff is not None and criteria.after is not None:
        delete_reason = "Within target date range"
    elif cutoff is not None:
        delete_reason = "Before cutoff date"
    else:
        delete_reason = "On or after lower bound"

    return RecordDecision(record=record, should_delete=True, reason=delete_reason)


def build_deletion_plan(
    records: Sequence[BlueskyRecord],
    criteria: DeletionCriteria,
    *,
    now: datetime | None = None,
    pinned_post_uri: str | None = None,
) -> DeletionPlan:
    """Evaluate all records and produce an immutable DeletionPlan."""
    evaluated_at = _require_utc(now, "now") if now is not None else datetime.now(UTC)
    cutoff = resolve_cutoff(criteria, evaluated_at)
    match_pattern = _compile_optional_regex(criteria.match_text, "--match-text")
    exclude_pattern = _compile_optional_regex(criteria.exclude_text, "--exclude-text")

    decisions: list[RecordDecision] = []
    selected_deletes = 0
    for record in records:
        decision = evaluate_record(
            record,
            criteria,
            cutoff=cutoff,
            pinned_post_uri=pinned_post_uri,
            match_pattern=match_pattern,
            exclude_pattern=exclude_pattern,
        )
        if decision.should_delete:
            if criteria.max_deletes is not None and selected_deletes >= criteria.max_deletes:
                decision = RecordDecision(
                    record=decision.record,
                    should_delete=False,
                    reason=f"Skipped: max-deletes cap ({criteria.max_deletes})",
                )
            else:
                selected_deletes += 1
        decisions.append(decision)

    return DeletionPlan(
        criteria=criteria,
        evaluated_at=evaluated_at,
        cutoff=cutoff,
        decisions=tuple(decisions),
    )
