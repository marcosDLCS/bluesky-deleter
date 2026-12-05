"""Single-command Typer CLI entry point for Bluesky Deleter (bdel)."""

from __future__ import annotations

import getpass
import os
import time
from typing import TYPE_CHECKING

import typer

from src.domain.exceptions import AuthError, BdelError, ValidationError
from src.presentation.console import console

if TYPE_CHECKING:
    from src.client import AtProtoClient
    from src.domain.models import DeletionCriteria

app = typer.Typer(
    name="bdel",
    help="Delete Bluesky posts, replies, reposts, and likes safely by date and retention criteria.",
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _version_callback(value: bool) -> None:
    """Display active CalVer version and exit eagerly."""
    if not value:
        return
    from src.presentation.views import render_version
    from src.version import get_version

    render_version(get_version(), target_console=console)
    raise typer.Exit(code=0)


def _redact_secret(text: str, secret: str | None) -> str:
    """Scrub ephemeral secrets from error output before printing."""
    if secret:
        return text.replace(secret, "[REDACTED]")
    return text


def _resolve_credentials(handle: str | None) -> tuple[str, str]:
    """Resolve Bluesky handle and App Password without persisting secrets."""
    clean_handle = (handle or "").strip()
    if not clean_handle:
        raise ValidationError("Bluesky handle is required (--handle or BLUESKY_HANDLE).")

    password = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not password:
        password = getpass.getpass(f"App Password for {clean_handle}: ").strip()
    if not password:
        raise AuthError("Bluesky App Password cannot be empty.")

    return clean_handle, password


def _create_client(pds_url: str) -> AtProtoClient:
    """Instantiate AtProtoClient for the configured PDS endpoint."""
    from src.client import AtProtoClient

    return AtProtoClient(pds_url=pds_url)


def _build_criteria(
    *,
    keep_days: int | None,
    before: str | None,
    after: str | None,
    types: str,
    keep_pinned: bool,
    match_text: str | None = None,
    exclude_text: str | None = None,
    max_likes: int | None = None,
    max_deletes: int | None = None,
) -> DeletionCriteria:
    """Parse CLI options into a validated DeletionCriteria object."""
    from src.criteria import parse_record_types, parse_utc_date
    from src.domain.models import DeletionCriteria

    record_types = parse_record_types(types)
    before_dt = parse_utc_date(before) if before is not None else None
    after_dt = parse_utc_date(after) if after is not None else None

    return DeletionCriteria(
        record_types=record_types,
        keep_days=keep_days,
        before=before_dt,
        after=after_dt,
        keep_pinned=keep_pinned,
        match_text=match_text,
        exclude_text=exclude_text,
        max_likes=max_likes,
        max_deletes=max_deletes,
    )


@app.command()
def run(
    handle: str | None = typer.Option(
        None,
        "--handle",
        "-u",
        envvar="BLUESKY_HANDLE",
        help="Bluesky handle or DID (or set BLUESKY_HANDLE).",
    ),
    pds: str = typer.Option(
        "https://bsky.social",
        "--pds",
        envvar="BLUESKY_PDS",
        help="AT Protocol PDS base URL.",
    ),
    keep_days: int | None = typer.Option(
        None,
        "--keep-days",
        "-d",
        min=0,
        help="Keep records within the last N days (e.g. 90).",
    ),
    before: str | None = typer.Option(
        None,
        "--before",
        help="Delete records strictly before UTC date (YYYY-MM-DD or ISO-8601).",
    ),
    after: str | None = typer.Option(
        None,
        "--after",
        help="Delete records on or after UTC date (YYYY-MM-DD or ISO-8601).",
    ),
    types: str = typer.Option(
        "all",
        "--types",
        "-t",
        help="Comma-separated types: posts,replies,reposts,likes or all.",
    ),
    keep_pinned: bool = typer.Option(
        True,
        "--keep-pinned/--no-keep-pinned",
        help="Protect pinned post from deletion.",
    ),
    match_text: str | None = typer.Option(
        None,
        "--match-text",
        help="Only target records matching substring or regex (case-insensitive).",
    ),
    exclude_text: str | None = typer.Option(
        None,
        "--exclude-text",
        help="Preserve records matching substring or regex (case-insensitive).",
    ),
    max_likes: int | None = typer.Option(
        None,
        "--max-likes",
        min=0,
        help="Only target posts/replies with likeCount <= N.",
    ),
    max_deletes: int | None = typer.Option(
        None,
        "--max-deletes",
        min=1,
        help="Cap deletions to at most N records per run.",
    ),
    execute: bool = typer.Option(
        False,
        "--execute",
        help="Execute deletions remotely (default is dry-run preview).",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Skip interactive confirmation prompt when --execute is set.",
    ),
    _version: bool | None = typer.Option(
        None,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show active CalVer version and exit.",
    ),
) -> None:
    """Preview (dry-run) or delete Bluesky records matching retention criteria."""
    app_password: str | None = None
    try:
        criteria = _build_criteria(
            keep_days=keep_days,
            before=before,
            after=after,
            types=types,
            keep_pinned=keep_pinned,
            match_text=match_text,
            exclude_text=exclude_text,
            max_likes=max_likes,
            max_deletes=max_deletes,
        )
        clean_handle, app_password = _resolve_credentials(handle)

        from src.presentation.views import create_progress, render_preview, render_stats
        from src.runner import execute_deletion_plan, plan_deletion

        started_at = time.monotonic()
        with _create_client(pds) as client:
            client.login(clean_handle, app_password)

            with create_progress(target_console=console) as progress:
                fetch_task = progress.add_task("Fetching records", total=None)
                plan = plan_deletion(
                    client,
                    criteria,
                    on_fetch_progress=lambda count: progress.advance(fetch_task, count),
                )

            render_preview(plan, clean_handle, dry_run=not execute, target_console=console)

            should_execute = execute
            if execute and plan.to_delete and not yes:
                confirmed = typer.confirm(
                    f"Delete {len(plan.to_delete):,} targeted record(s) for @{clean_handle}?",
                    default=False,
                )
                if not confirmed:
                    console.print("[warning]Aborted: no records were deleted.[/warning]")
                    raise typer.Exit(code=0)

            if should_execute and plan.to_delete:
                with create_progress(target_console=console) as progress:
                    del_task = progress.add_task("Deleting records", total=len(plan.to_delete))
                    stats = execute_deletion_plan(
                        client,
                        plan,
                        execute=True,
                        started_at=started_at,
                        on_delete_progress=lambda count: progress.advance(del_task, count),
                    )
            else:
                stats = execute_deletion_plan(
                    client,
                    plan,
                    execute=False,
                    started_at=started_at,
                )

            render_stats(stats, clean_handle, target_console=console)

    except typer.Exit, typer.Abort:
        raise
    except BdelError as err:
        safe_msg = _redact_secret(str(err), app_password)
        console.print(f"\n[danger]Error:[/danger] {safe_msg}\n")
        raise typer.Exit(code=1) from err
    except Exception as exc:
        safe_msg = _redact_secret(str(exc), app_password)
        console.print(f"\n[danger]Unexpected error:[/danger] {safe_msg}\n")
        raise typer.Exit(code=1) from exc


def main() -> None:
    """Invoke the root Typer CLI application."""
    app()


if __name__ == "__main__":
    main()
