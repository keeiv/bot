"""The start-up screen, drawn step by step while the bot comes up."""

from collections.abc import Sequence
from typing import Optional

from rich import box
from rich.align import Align
from rich.console import Group
from rich.console import RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.control_panel import launch
from src.control_panel import logo
from src.control_panel import theme
from src.control_panel.render.base import _width
from src.control_panel.render.base import SPINNER

# ── launch screen ─────────────────────────────────────────────────
STEP_MARKS = {
    launch.PENDING: ("○", theme.DIM),
    launch.OK: ("✓", theme.OK),
    launch.WARN: ("!", theme.WARN),
    launch.FAIL: ("✗", theme.ERR),
    launch.SKIP: ("–", theme.DIM),
}
LOGO_ROW_SECONDS = 0.07  # the logo is drawn in from the top, one row at a time


def _progress_bar(fraction: float, width: int = 40) -> Text:
    bar = Text(no_wrap=True)
    filled = round(min(max(fraction, 0.0), 1.0) * width)
    for index in range(width):
        if index < filled:
            bar.append("━", style=theme.gradient_colour(index / max(width - 1, 1)))
        else:
            bar.append("─", style=theme.BORDER)
    return bar


def _step_table(steps: Sequence[launch.Step], spinner: int) -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(width=1)
    table.add_column(no_wrap=True)
    table.add_column(no_wrap=True, overflow="ellipsis")
    for step in steps:
        if step.state == launch.RUNNING:
            mark = Text(SPINNER[spinner % len(SPINNER)], style=f"bold {theme.ACCENT}")
            label_style = f"bold {theme.TEXT}"
            detail_style = theme.MUTED
        else:
            symbol, colour = STEP_MARKS[step.state]
            mark = Text(symbol, style=f"bold {colour}")
            label_style = theme.TEXT if step.state != launch.PENDING else theme.DIM
            detail_style = {
                launch.WARN: theme.WARN,
                launch.FAIL: theme.ERR,
            }.get(step.state, theme.DIM)
        table.add_row(
            mark,
            Text(f"{step.label:<6}", style=label_style),
            Text(step.detail, style=detail_style),
        )
    return table


def launch_screen(
    title: str,
    steps: Sequence[launch.Step],
    outcome: Optional[tuple[bool, str]],
    *,
    progress: float,
    elapsed: float,
    spinner: int,
    width: int,
    height: int,
) -> RenderableType:
    """The animated start-up screen: logo, a progress sweep, and the checklist."""
    width = min(_width(width), 96)
    # What is left for the logo once the text and the frame have their rows.
    spare = height - (len(steps) + 9)
    logo_rows = max(min(spare, 12), 0)
    parts: list[RenderableType] = []
    if logo_rows >= 4:
        shown = int(elapsed / LOGO_ROW_SECONDS) + 1
        parts += [
            Align.center(logo.logo_text(logo_rows * 2, visible_rows=shown)),
            Text(""),
        ]
    heading = Text(justify="center")
    heading.append_text(theme.gradient("B O T ."))
    heading.append(f"   {title}", style=f"bold {theme.TEXT}")
    parts += [
        Align.center(heading),
        Align.center(_progress_bar(progress)),
        Text(""),
        Align.center(_step_table(steps, spinner)),
        Text(""),
    ]
    border = theme.ACCENT
    if outcome is not None:
        ok, message = outcome
        states = {step.state for step in steps}
        border = theme.OK if ok and launch.WARN not in states else theme.WARN
        if not ok:
            border = theme.ERR
        closing = Text(justify="center")
        closing.append(
            "✓ " if ok else "✗ ", style=f"bold {theme.OK if ok else theme.ERR}"
        )
        closing.append(message, style=theme.OK if ok else theme.ERR)
        closing.append("   按任意鍵繼續", style=theme.DIM)
        parts.append(Align.center(closing))
    else:
        parts.append(Text(""))
    return Align.center(
        Panel(
            Group(*parts),
            box=box.ROUNDED,
            border_style=border,
            padding=(0, 3),
            width=width,
        ),
        vertical="middle",
        height=max(height - 1, 10),
    )
