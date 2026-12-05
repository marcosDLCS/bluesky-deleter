"""Tests for 80-column Rich console views and semantic theme adherence."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from src.domain import (
    BlueskyRecord,
    DeletionCriteria,
    DeletionPlan,
    DeletionStats,
    RecordDecision,
    RecordType,
)
from src.presentation import (
    create_console,
    create_progress,
    render_preview,
    render_stats,
    render_version,
)

SYNTHETIC_DID = "did:plc:000000000000000000000001"
SYNTHETIC_HANDLE = "alice.test.invalid"


def _make_record(rkey: str, record_type: RecordType, text: str = "") -> BlueskyRecord:
    return BlueskyRecord(
        uri=f"at://{SYNTHETIC_DID}/{record_type.collection}/{rkey}",
        cid=f"cid-{rkey}",
        rkey=rkey,
        collection=record_type.collection,
        record_type=record_type,
        created_at=datetime(2026, 1, 10, 12, 0, tzinfo=UTC),
        text=text,
        subject_uri=(
            f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kref"
            if record_type in (RecordType.LIKE, RecordType.REPOST)
            else None
        ),
    )


def _assert_within_80_cols(output: str) -> None:
    lines = output.splitlines()
    assert lines
    for line in lines:
        assert len(line) <= 80, f"Line exceeds 80 columns ({len(line)}): {line}"


def test_views_use_no_raw_color_literals() -> None:
    views_path = Path(__file__).resolve().parent.parent / "src" / "presentation" / "views.py"
    source = views_path.read_text(encoding="utf-8")
    raw_colors = re.findall(
        r"(?:\[/?(?:bold\s+)?(?:red|green|yellow|blue|cyan|magenta|white|bright_\w+)\])|"
        r'(?:style\s*=\s*"(?:red|green|yellow|blue|cyan|magenta|white|bright_\w+)")',
        source,
    )
    assert raw_colors == []


def test_render_version_within_80_columns() -> None:
    rec_console = create_console(width=80, record=True)
    render_version("2026.12.006", target_console=rec_console)
    output = rec_console.export_text()
    _assert_within_80_cols(output)
    assert "2026.12.006" in output


def test_render_preview_zero_matches_and_multi_item() -> None:
    criteria = DeletionCriteria(keep_days=90)
    now = datetime(2026, 12, 5, tzinfo=UTC)
    cutoff = datetime(2026, 9, 6, tzinfo=UTC)

    empty_plan = DeletionPlan(criteria=criteria, evaluated_at=now, cutoff=cutoff, decisions=())
    c_empty = create_console(width=80, record=True)
    render_preview(empty_plan, SYNTHETIC_HANDLE, dry_run=True, target_console=c_empty)
    out_empty = c_empty.export_text()
    _assert_within_80_cols(out_empty)
    assert "No records match deletion criteria" in out_empty

    decisions = tuple(
        [
            RecordDecision(
                record=_make_record(
                    f"3kpost{idx}",
                    RecordType.POST,
                    text="A fairly long synthetic Bluesky post message that tests wrapping and truncation cleanly",
                ),
                should_delete=True,
                reason="Older than 90 days",
            )
            for idx in range(7)
        ]
        + [
            RecordDecision(
                record=_make_record("3kpinned", RecordType.POST, text="Pinned post"),
                should_delete=False,
                reason="Protected: pinned post",
            ),
            RecordDecision(
                record=_make_record("3klike1", RecordType.LIKE),
                should_delete=True,
                reason="Older than 90 days",
            ),
        ]
    )
    full_plan = DeletionPlan(
        criteria=criteria,
        evaluated_at=now,
        cutoff=cutoff,
        decisions=decisions,
    )
    c_full = create_console(width=80, record=True)
    render_preview(full_plan, SYNTHETIC_HANDLE, dry_run=True, max_samples=5, target_console=c_full)
    out_full = c_full.export_text()
    _assert_within_80_cols(out_full)
    assert "DRY-RUN PREVIEW" in out_full
    assert "Sample Target Records (5 of 8)" in out_full


def test_render_stats_dry_run_and_execute_states() -> None:
    by_type = {
        RecordType.POST: (1, 2),
        RecordType.REPLY: (0, 0),
        RecordType.REPOST: (0, 0),
        RecordType.LIKE: (0, 1),
    }

    dry_stats = DeletionStats(
        dry_run=True,
        scanned=4,
        kept=1,
        protected=1,
        targeted=3,
        deleted=0,
        failed=0,
        elapsed_seconds=0.45,
        by_type=by_type,
    )
    c_dry = create_console(width=80, record=True)
    render_stats(dry_stats, SYNTHETIC_HANDLE, target_console=c_dry)
    out_dry = c_dry.export_text()
    _assert_within_80_cols(out_dry)
    assert "DRY-RUN COMPLETE" in out_dry
    assert "--execute" in out_dry

    exec_stats = DeletionStats(
        dry_run=False,
        scanned=4,
        kept=1,
        protected=1,
        targeted=3,
        deleted=2,
        failed=1,
        elapsed_seconds=1.25,
        by_type=by_type,
        errors=("3kbad: RecordNotFound",),
    )
    c_exec = create_console(width=80, record=True)
    render_stats(exec_stats, SYNTHETIC_HANDLE, target_console=c_exec)
    out_exec = c_exec.export_text()
    _assert_within_80_cols(out_exec)
    assert "COMPLETED WITH ERRORS" in out_exec
    assert "3kbad: RecordNotFound" in out_exec


def test_create_progress_advances_cleanly() -> None:
    rec_console = create_console(width=80, record=True)
    with create_progress(target_console=rec_console) as progress:
        task_id = progress.add_task("Fetching records", total=2)
        progress.advance(task_id, 2)
