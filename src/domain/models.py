"""Pure domain models for Bluesky Deleter (bdel)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from src.domain.exceptions import ValidationError


class RecordType(StrEnum):
    """Supported Bluesky record types targeted by deletion workflows."""

    POST = "posts"
    REPLY = "replies"
    REPOST = "reposts"
    LIKE = "likes"

    @property
    def collection(self) -> str:
        """Return the AT Protocol lexicon collection NSID for this record type."""
        if self in (RecordType.POST, RecordType.REPLY):
            return "app.bsky.feed.post"
        if self is RecordType.REPOST:
            return "app.bsky.feed.repost"
        return "app.bsky.feed.like"


ALL_RECORD_TYPES: tuple[RecordType, ...] = (
    RecordType.POST,
    RecordType.REPLY,
    RecordType.REPOST,
    RecordType.LIKE,
)


def _require_aware_datetime(value: datetime, field_name: str) -> None:
    """Ensure datetime fields carry explicit timezone info."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValidationError(f"'{field_name}' must be a timezone-aware UTC datetime.")


@dataclass(frozen=True)
class AccountSession:
    """Authenticated AT Protocol session state with secrets excluded from repr."""

    did: str
    handle: str
    access_jwt: str = field(repr=False)
    refresh_jwt: str = field(repr=False)
    pds_url: str = "https://bsky.social"


@dataclass(frozen=True)
class BlueskyRecord:
    """Canonical representation of an authored or liked Bluesky repository record."""

    uri: str
    cid: str
    rkey: str
    collection: str
    record_type: RecordType
    created_at: datetime
    text: str = ""
    subject_uri: str | None = None
    like_count: int | None = None

    def __post_init__(self) -> None:
        _require_aware_datetime(self.created_at, "created_at")


@dataclass(frozen=True)
class DeletionCriteria:
    """Validated filtering rules controlling which Bluesky records are kept or deleted."""

    record_types: frozenset[RecordType] = frozenset(ALL_RECORD_TYPES)
    keep_days: int | None = None
    before: datetime | None = None
    after: datetime | None = None
    keep_pinned: bool = True
    match_text: str | None = None
    exclude_text: str | None = None
    max_likes: int | None = None
    max_deletes: int | None = None

    def __post_init__(self) -> None:
        if not self.record_types:
            raise ValidationError("At least one record type must be selected.")
        if self.keep_days is None and self.before is None and self.after is None:
            raise ValidationError(
                "Specify at least one date/retention rule (--keep-days, --before, or --after)."
            )
        if self.keep_days is not None and self.before is not None:
            raise ValidationError("'keep_days' and 'before' cannot be combined.")
        if self.keep_days is not None and self.keep_days < 0:
            raise ValidationError("'keep_days' must be zero or greater.")
        if self.before is not None:
            _require_aware_datetime(self.before, "before")
        if self.after is not None:
            _require_aware_datetime(self.after, "after")
        if self.before is not None and self.after is not None and self.after >= self.before:
            raise ValidationError("'after' must be strictly earlier than 'before'.")
        if self.max_likes is not None and self.max_likes < 0:
            raise ValidationError("'max_likes' must be zero or greater.")
        if self.max_deletes is not None and self.max_deletes < 1:
            raise ValidationError("'max_deletes' must be 1 or greater.")
        if self.match_text is not None:
            try:
                re.compile(self.match_text, re.IGNORECASE)
            except re.error as exc:
                raise ValidationError(f"Invalid '--match-text' regex: {exc}") from exc
        if self.exclude_text is not None:
            try:
                re.compile(self.exclude_text, re.IGNORECASE)
            except re.error as exc:
                raise ValidationError(f"Invalid '--exclude-text' regex: {exc}") from exc


@dataclass(frozen=True)
class RecordDecision:
    """Outcome of evaluating a single record against DeletionCriteria."""

    record: BlueskyRecord
    should_delete: bool
    reason: str


@dataclass(frozen=True)
class DeletionPlan:
    """Complete evaluation plan produced prior to executing remote deletions."""

    criteria: DeletionCriteria
    evaluated_at: datetime
    cutoff: datetime | None
    decisions: tuple[RecordDecision, ...] = ()

    @property
    def to_delete(self) -> tuple[RecordDecision, ...]:
        """Return decisions targeting records for deletion."""
        return tuple(decision for decision in self.decisions if decision.should_delete)

    @property
    def to_keep(self) -> tuple[RecordDecision, ...]:
        """Return decisions preserving records."""
        return tuple(decision for decision in self.decisions if not decision.should_delete)

    @property
    def protected_count(self) -> int:
        """Count records explicitly preserved by safety protections (e.g., pinned posts)."""
        return sum(
            1
            for decision in self.decisions
            if not decision.should_delete and "pinned" in decision.reason.lower()
        )

    @property
    def total_scanned(self) -> int:
        """Return total number of records evaluated in this plan."""
        return len(self.decisions)

    def counts_by_type(self) -> dict[RecordType, tuple[int, int]]:
        """Return mapping of RecordType -> (kept_count, delete_count)."""
        counts: dict[RecordType, list[int]] = {rt: [0, 0] for rt in ALL_RECORD_TYPES}
        for decision in self.decisions:
            bucket = counts[decision.record.record_type]
            if decision.should_delete:
                bucket[1] += 1
            else:
                bucket[0] += 1
        return {rt: (kept, delete) for rt, (kept, delete) in counts.items()}


@dataclass(frozen=True)
class DeletionStats:
    """Aggregated outcome metrics for a dry-run or executed deletion run."""

    dry_run: bool
    scanned: int
    kept: int
    protected: int
    targeted: int
    deleted: int
    failed: int
    elapsed_seconds: float
    by_type: dict[RecordType, tuple[int, int]]
    errors: tuple[str, ...] = ()
