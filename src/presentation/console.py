"""Rich console instance and semantic theme tokens for Bluesky Deleter."""

from __future__ import annotations

from rich.console import Console
from rich.theme import Theme

CUSTOM_THEME = Theme(
    {
        "brand": "bold bright_cyan",
        "info": "cyan",
        "warning": "yellow",
        "danger": "bold red",
        "success": "bold green",
        "metric": "bold bright_cyan",
        "dimmed": "dim white",
        "value": "white",
        "value.strong": "bold white",
        "title": "bold bright_yellow",
        "panel.title": "bold bright_cyan",
        "panel.border": "cyan",
        "panel.border.success": "green",
        "panel.border.warning": "yellow",
        "panel.border.danger": "red",
        "table.header": "bold cyan",
        "badge.dry_run": "bold yellow",
        "badge.execute": "bold red",
    }
)

console = Console(theme=CUSTOM_THEME)


def create_console(*, width: int | None = None, record: bool = False) -> Console:
    """Create a Console configured with CUSTOM_THEME."""
    return Console(theme=CUSTOM_THEME, width=width, record=record)
