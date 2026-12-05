"""80-column Rich views for version, dry-run preview, progress, and deletion stats."""

from __future__ import annotations

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table
from rich.text import Text

from src.domain.models import (
    ALL_RECORD_TYPES,
    BlueskyRecord,
    DeletionCriteria,
    DeletionPlan,
    DeletionStats,
)
from src.presentation.console import console


def _target_console(target_console: Console | None) -> Console:
    return target_console if target_console is not None else console


def _truncate(text: str, max_len: int) -> str:
    single_line = " ".join(text.split())
    if len(single_line) <= max_len:
        return single_line
    return single_line[: max_len - 1] + "…"


def _format_criteria_summary(criteria: DeletionCriteria, plan: DeletionPlan) -> str:
    parts: list[str] = []
    if criteria.keep_days is not None:
        parts.append(f"keep-days={criteria.keep_days}")
    if plan.cutoff is not None and criteria.before is not None:
        parts.append(f"before={plan.cutoff.strftime('%Y-%m-%d')}")
    elif plan.cutoff is not None:
        parts.append(f"cutoff={plan.cutoff.strftime('%Y-%m-%d')}")
    if criteria.after is not None:
        parts.append(f"after={criteria.after.strftime('%Y-%m-%d')}")
    types_str = ",".join(rt.value for rt in ALL_RECORD_TYPES if rt in criteria.record_types)
    parts.append(f"types={types_str}")
    parts.append(f"pinned={'keep' if criteria.keep_pinned else 'allow'}")
    if criteria.match_text is not None:
        parts.append(f"match={_truncate(criteria.match_text, 16)}")
    if criteria.exclude_text is not None:
        parts.append(f"exclude={_truncate(criteria.exclude_text, 16)}")
    if criteria.max_likes is not None:
        parts.append(f"max-likes={criteria.max_likes}")
    if criteria.max_deletes is not None:
        parts.append(f"max-deletes={criteria.max_deletes}")
    return " · ".join(parts)


def _format_record_preview(record: BlueskyRecord) -> str:
    if record.text.strip():
        return _truncate(record.text, 24)
    if record.subject_uri:
        rkey_part = record.subject_uri.rsplit("/", maxsplit=1)[-1]
        return _truncate(f"-> {rkey_part}", 24)
    return _truncate(record.rkey, 24)


def render_version(version: str, *, target_console: Console | None = None) -> None:
    """Render the active CalVer version panel within 80 columns."""
    out = _target_console(target_console)
    width = min(80, out.width)
    body = Text.assemble(
        ("bdel ", "brand"),
        ("v", "dimmed"),
        (version, "metric"),
        ("  ·  Bluesky retention & cleanup CLI", "dimmed"),
    )
    panel = Panel(
        body,
        box=box.ROUNDED,
        border_style="panel.border",
        width=width,
        padding=(0, 1),
    )
    out.print(panel)


def create_progress(*, target_console: Console | None = None) -> Progress:
    """Create a compact 80-column Rich progress bar using semantic theme tokens."""
    out = _target_console(target_console)
    return Progress(
        TextColumn("[info]{task.description}[/info]"),
        BarColumn(
            bar_width=24,
            complete_style="metric",
            finished_style="success",
            pulse_style="info",
        ),
        TaskProgressColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=out,
        transient=True,
    )


def render_preview(
    plan: DeletionPlan,
    handle: str,
    *,
    dry_run: bool = True,
    max_samples: int = 5,
    target_console: Console | None = None,
) -> None:
    """Render dry-run or pre-execution preview summary, breakdown, and sample rows."""
    out = _target_console(target_console)
    width = min(80, out.width)

    mode_badge = "[badge.dry_run]DRY-RUN PREVIEW[/badge.dry_run]"
    if not dry_run:
        mode_badge = "[badge.execute]EXECUTION PLAN[/badge.execute]"

    criteria_line = _truncate(_format_criteria_summary(plan.criteria, plan), width - 6)
    kpi_line = (
        f"[dimmed]Scanned:[/dimmed] [value.strong]{plan.total_scanned:,}[/value.strong]   "
        f"[dimmed]Delete:[/dimmed] [danger]{len(plan.to_delete):,}[/danger]   "
        f"[dimmed]Keep:[/dimmed] [success]{len(plan.to_keep):,}[/success]   "
        f"[dimmed]Protected:[/dimmed] [warning]{plan.protected_count:,}[/warning]"
    )
    header_body = Group(
        Text.from_markup(f"{mode_badge}  [dimmed]@[/dimmed][brand]{_truncate(handle, 42)}[/brand]"),
        Text.from_markup(f"[dimmed]{criteria_line}[/dimmed]"),
        Text.from_markup(kpi_line),
    )
    out.print(
        Panel(
            header_body,
            title="[panel.title]bdel Preview[/panel.title]",
            box=box.ROUNDED,
            border_style="panel.border.warning" if dry_run else "panel.border.danger",
            width=width,
            padding=(0, 1),
        )
    )

    counts = plan.counts_by_type()
    breakdown = Table(
        box=box.ROUNDED,
        border_style="panel.border",
        header_style="table.header",
        width=width,
        show_footer=True,
        footer_style="value.strong",
    )
    breakdown.add_column("Type", no_wrap=True, footer="TOTAL")
    breakdown.add_column("Kept", justify="right", no_wrap=True, footer=f"{len(plan.to_keep):,}")
    breakdown.add_column("Delete", justify="right", no_wrap=True, footer=f"{len(plan.to_delete):,}")
    breakdown.add_column("Total", justify="right", no_wrap=True, footer=f"{plan.total_scanned:,}")

    for rt in ALL_RECORD_TYPES:
        kept, to_del = counts[rt]
        total = kept + to_del
        if total == 0 and rt not in plan.criteria.record_types:
            continue
        del_cell = f"[danger]{to_del:,}[/danger]" if to_del > 0 else f"[dimmed]{to_del:,}[/dimmed]"
        breakdown.add_row(rt.value, f"[success]{kept:,}[/success]", del_cell, f"{total:,}")

    out.print(breakdown)

    targets = plan.to_delete
    if not targets:
        out.print(
            Panel(
                Text.from_markup("[success]No records match deletion criteria.[/success]"),
                box=box.ROUNDED,
                border_style="panel.border.success",
                width=width,
                padding=(0, 1),
            )
        )
        return

    sample_limit = max(0, max_samples)
    if sample_limit > 0:
        sample_table = Table(
            title=f"[title]Sample Target Records ({min(sample_limit, len(targets))} of {len(targets):,})[/title]",
            box=box.ROUNDED,
            border_style="panel.border",
            header_style="table.header",
            width=width,
        )
        sample_table.add_column("Date", no_wrap=True, width=10)
        sample_table.add_column("Type", no_wrap=True, width=7)
        sample_table.add_column("Preview", no_wrap=True, width=24)
        sample_table.add_column("Reason", no_wrap=True, width=22)

        for decision in targets[:sample_limit]:
            rec = decision.record
            sample_table.add_row(
                rec.created_at.strftime("%Y-%m-%d"),
                rec.record_type.value,
                _format_record_preview(rec),
                _truncate(decision.reason, 22),
            )
        out.print(sample_table)


def render_stats(
    stats: DeletionStats,
    handle: str,
    *,
    target_console: Console | None = None,
) -> None:
    """Render final dry-run or execution statistics within 80 columns."""
    out = _target_console(target_console)
    width = min(80, out.width)

    if stats.dry_run:
        border_token = "panel.border.warning"
        status_label = "[badge.dry_run]DRY-RUN COMPLETE[/badge.dry_run]"
        action_metric = f"[dimmed]Targeted:[/dimmed] [warning]{stats.targeted:,}[/warning]"
    elif stats.failed > 0:
        border_token = "panel.border.danger"
        status_label = "[danger]COMPLETED WITH ERRORS[/danger]"
        action_metric = f"[dimmed]Deleted:[/dimmed] [success]{stats.deleted:,}[/success]"
    else:
        border_token = "panel.border.success"
        status_label = "[success]DELETION COMPLETE[/success]"
        action_metric = f"[dimmed]Deleted:[/dimmed] [success]{stats.deleted:,}[/success]"

    lines: list[Text] = [
        Text.from_markup(
            f"{status_label}  [dimmed]@[/dimmed][brand]{_truncate(handle, 40)}[/brand]"
        ),
        Text.from_markup(
            f"[dimmed]Scanned:[/dimmed] [value.strong]{stats.scanned:,}[/value.strong]   "
            f"[dimmed]Kept:[/dimmed] [success]{stats.kept:,}[/success]   "
            f"[dimmed]Protected:[/dimmed] [warning]{stats.protected:,}[/warning]"
        ),
        Text.from_markup(
            f"{action_metric}   "
            f"[dimmed]Failed:[/dimmed] [{'danger' if stats.failed else 'dimmed'}]{stats.failed:,}[/{'danger' if stats.failed else 'dimmed'}]   "
            f"[dimmed]Elapsed:[/dimmed] [metric]{stats.elapsed_seconds:.2f}s[/metric]"
        ),
    ]

    type_parts = [
        f"{rt.value}: {kept:,} kept / {removed:,} {'target' if stats.dry_run else 'del'}"
        for rt in ALL_RECORD_TYPES
        for kept, removed in [stats.by_type.get(rt, (0, 0))]
        if kept + removed > 0
    ]
    if type_parts:
        lines.append(
            Text.from_markup(f"[dimmed]{_truncate(' · '.join(type_parts), width - 6)}[/dimmed]")
        )

    if stats.errors:
        lines.append(Text.from_markup("[danger]Sample errors:[/danger]"))
        for err in stats.errors[:5]:
            lines.append(Text.from_markup(f"[danger]• {_truncate(err, width - 8)}[/danger]"))

    if stats.dry_run and stats.targeted > 0:
        lines.append(
            Text.from_markup(
                "[info]Dry-run only: re-run with --execute to delete targeted records.[/info]"
            )
        )

    out.print(
        Panel(
            Group(*lines),
            title="[panel.title]bdel Stats[/panel.title]",
            box=box.ROUNDED,
            border_style=border_token,
            width=width,
            padding=(0, 1),
        )
    )
