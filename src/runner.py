"""Lightweight dry-run and deletion workflow runner with stats aggregation."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from src.client import AtProtoClient
from src.criteria import build_deletion_plan
from src.domain.models import (
    ALL_RECORD_TYPES,
    DeletionCriteria,
    DeletionPlan,
    DeletionStats,
    RecordType,
)


@dataclass(frozen=True)
class RunOutcome:
    """Combined evaluation plan and execution statistics from a workflow run."""

    plan: DeletionPlan
    stats: DeletionStats


def plan_deletion(
    client: AtProtoClient,
    criteria: DeletionCriteria,
    *,
    now: datetime | None = None,
    on_fetch_progress: Callable[[int], None] | None = None,
) -> DeletionPlan:
    """Fetch targeted records (and pinned post / likes if needed) and build a DeletionPlan."""
    evaluated_at = (
        now.astimezone(UTC) if now is not None and now.tzinfo else (now or datetime.now(UTC))
    )

    pinned_post_uri: str | None = None
    if criteria.keep_pinned and RecordType.POST in criteria.record_types:
        pinned_post_uri = client.get_pinned_post_uri()

    records = client.fetch_records(criteria.record_types, on_progress=on_fetch_progress)

    if criteria.max_likes is not None and (
        RecordType.POST in criteria.record_types or RecordType.REPLY in criteria.record_types
    ):
        pre_criteria = replace(criteria, max_likes=None, max_deletes=None)
        pre_plan = build_deletion_plan(
            records,
            pre_criteria,
            now=evaluated_at,
            pinned_post_uri=pinned_post_uri,
        )
        candidate_uris = [
            decision.record.uri
            for decision in pre_plan.to_delete
            if decision.record.record_type in (RecordType.POST, RecordType.REPLY)
        ]
        if candidate_uris:
            like_counts = client.get_post_like_counts(candidate_uris)
            candidate_set = set(candidate_uris)
            records = [
                replace(record, like_count=like_counts.get(record.uri, 0))
                if record.uri in candidate_set
                else record
                for record in records
            ]

    return build_deletion_plan(
        records,
        criteria,
        now=evaluated_at,
        pinned_post_uri=pinned_post_uri,
    )


def execute_deletion_plan(
    client: AtProtoClient,
    plan: DeletionPlan,
    *,
    execute: bool = False,
    on_delete_progress: Callable[[int], None] | None = None,
    started_at: float | None = None,
) -> DeletionStats:
    """Execute a DeletionPlan (only when execute=True) and return DeletionStats."""
    start_ts = time.monotonic() if started_at is None else started_at
    targeted_decisions = plan.to_delete
    targeted_count = len(targeted_decisions)
    kept_count = len(plan.to_keep)
    protected_count = plan.protected_count

    if not execute or targeted_count == 0:
        return DeletionStats(
            dry_run=not execute,
            scanned=plan.total_scanned,
            kept=kept_count,
            protected=protected_count,
            targeted=targeted_count,
            deleted=0,
            failed=0,
            elapsed_seconds=max(0.0, time.monotonic() - start_ts),
            by_type=plan.counts_by_type(),
        )

    target_records = [decision.record for decision in targeted_decisions]
    deleted_count, failures = client.delete_records(
        target_records,
        on_progress=on_delete_progress,
    )
    failed_uris = {rec.uri for rec, _ in failures}

    by_type: dict[RecordType, list[int]] = {rt: [0, 0] for rt in ALL_RECORD_TYPES}
    for decision in plan.decisions:
        bucket = by_type[decision.record.record_type]
        if not decision.should_delete:
            bucket[0] += 1
        elif decision.record.uri not in failed_uris:
            bucket[1] += 1

    return DeletionStats(
        dry_run=False,
        scanned=plan.total_scanned,
        kept=kept_count,
        protected=protected_count,
        targeted=targeted_count,
        deleted=deleted_count,
        failed=len(failures),
        elapsed_seconds=max(0.0, time.monotonic() - start_ts),
        by_type={rt: (kept, removed) for rt, (kept, removed) in by_type.items()},
        errors=tuple(f"{rec.rkey}: {msg}" for rec, msg in failures),
    )


def run_deletion_workflow(
    client: AtProtoClient,
    criteria: DeletionCriteria,
    *,
    execute: bool = False,
    now: datetime | None = None,
    on_fetch_progress: Callable[[int], None] | None = None,
    on_delete_progress: Callable[[int], None] | None = None,
    confirm_fn: Callable[[DeletionPlan], bool] | None = None,
) -> RunOutcome:
    """Orchestrate fetch, criteria evaluation, optional confirmation, and deletion."""
    started_at = time.monotonic()
    plan = plan_deletion(
        client,
        criteria,
        now=now,
        on_fetch_progress=on_fetch_progress,
    )

    should_execute = execute
    if should_execute and plan.to_delete and confirm_fn is not None:
        should_execute = confirm_fn(plan)

    stats = execute_deletion_plan(
        client,
        plan,
        execute=should_execute,
        on_delete_progress=on_delete_progress,
        started_at=started_at,
    )
    return RunOutcome(plan=plan, stats=stats)
