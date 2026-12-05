"""Rich terminal presentation layer for Bluesky Deleter (bdel)."""

from __future__ import annotations

from src.presentation.console import CUSTOM_THEME, console, create_console
from src.presentation.views import (
    create_progress,
    render_preview,
    render_stats,
    render_version,
)

__all__ = [
    "CUSTOM_THEME",
    "console",
    "create_console",
    "create_progress",
    "render_preview",
    "render_stats",
    "render_version",
]
