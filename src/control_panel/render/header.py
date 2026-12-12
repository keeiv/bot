"""The top of the screen: the logo, the host's numbers and Nova."""

import platform
from typing import Optional

from rich import box
from rich.cells import cell_len
from rich.console import Group
from rich.console import RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.control_panel import logo
from src.control_panel import nova
from src.control_panel import theme
from src.control_panel.ai_usage import AiUsage
from src.control_panel.ai_usage import NO_USAGE
from src.control_panel.host import HostInfo
from src.control_panel.render.base import _width
from src.control_panel.state import Paths

# ── header ────────────────────────────────────────────────────────
LOGO_SIZE = 12  # columns; half as many rows
LOGO_MIN_WIDTH = 72
NOVA_TEXT_WIDTH = 10  # "無本地模型", the longest line
NOVA_SPRITE_MIN_WIDTH = 100  # narrower, Nova's column keeps only its text


def _title_line() -> Text:
    title = Text("✻  ", style=f"bold {theme.ACCENT}")
    title.append_text(theme.gradient("B O T ."))
    title.append("   機器人控制台", style=f"bold {theme.TEXT}")
    return title


def _fact(label: str, value: str, style: str = theme.MUTED) -> Text:
    line = Text(no_wrap=True, overflow="ellipsis")
    # Pad by display width so Chinese labels of different length line up.
    line.append(label + " " * (6 - cell_len(label)) + "  ", style=theme.DIM)
    line.append(value, style=style)
    return line


def host_lines(host: Optional[HostInfo]) -> list[Text]:
    """Three lines: machine, system and memory; processor; graphics."""
    if host is None:
        return [_fact("主機", "正在讀取硬體資訊…", theme.DIM), Text(""), Text("")]
    shape = f" · {host.cores} 核心 {host.threads} 執行緒" if host.cores else ""
    graphics = " ／ ".join(host.gpus) if host.gpus else "未偵測到顯示卡"
    # Memory sits on the short first line: a second graphics card's long name
    # is what gets cut when Nova takes the right of the header, not the memory.
    memory = f" · {host.memory_gb:.0f} GB 記憶體" if host.memory_gb else ""
    return [
        _fact("主機", f"{host.model_line} · {host.os_name}{memory}"),
        _fact("處理器", f"{host.cpu or '—'}{shape}"),
        _fact("顯示卡", graphics),
    ]


def usage_bar(usage: AiUsage, width: int = NOVA_TEXT_WIDTH) -> Text:
    """The AI allowance; grey from end to end while nothing can be measured."""
    bar = Text(no_wrap=True)
    fraction = usage.fraction if usage.connected else None
    filled = 0 if fraction is None else round(fraction * width)
    for index in range(width):
        if index < filled:
            bar.append("━", style=theme.gradient_colour(index / max(width - 1, 1)))
        else:
            bar.append("━", style=theme.BORDER)
    return bar


def nova_lines(usage: AiUsage) -> list[Text]:
    """Six lines beside Nova: its name, then what AI is in use and how much."""

    def line(value: str, style: str) -> Text:
        return Text(value, style=style, no_wrap=True, overflow="ellipsis")

    name = Text(no_wrap=True)
    name.append("諾瓦", style=f"bold {theme.TEXT}")
    name.append(" Nova", style=theme.DIM)
    if not usage.connected:
        state = line("休息中", theme.DIM)
    elif usage.fraction is not None:
        state = line(f"已用 {usage.fraction:.0%}", theme.MUTED)
    else:
        state = line(usage.note or "未計量", theme.MUTED if usage.note else theme.DIM)
    return [
        name,
        line("AI 用量", theme.DIM),
        line(usage.model or "無模型", theme.TEXT if usage.model else theme.MUTED),
        line(
            usage.local_model or "無本地模型",
            theme.TEXT if usage.local_model else theme.MUTED,
        ),
        usage_bar(usage),
        state,
    ]


def nova_block(usage: AiUsage, *, with_sprite: bool) -> RenderableType:
    """Nova and the AI usage; the sprite rests until a model is connected."""
    text = Group(*nova_lines(usage))
    if not with_sprite:
        return text
    grid = Table.grid(padding=(0, 1))
    grid.add_column(width=nova.WIDTH, no_wrap=True)
    grid.add_column(width=NOVA_TEXT_WIDTH, no_wrap=True)
    grid.add_row(nova.sprite("awake" if usage.connected else "resting"), text)
    return grid


def header(
    paths: Paths,
    width: int,
    host: Optional[HostInfo] = None,
    *,
    detailed: bool = False,
    ai: AiUsage = NO_USAGE,
) -> Panel:
    """The top box. ``detailed`` adds the logo, the hardware and Nova."""
    width = _width(width)
    if not detailed:
        body: RenderableType = Group(
            _title_line(),
            theme.brand_bar(min(width - 8, 44)),
            Text(str(paths.root), style=theme.MUTED, no_wrap=True, overflow="ellipsis"),
            Text(
                f"Python {platform.python_version()} · {platform.system()} "
                f"{platform.release()}",
                style=theme.DIM,
            ),
        )
    else:
        lines = Group(
            _title_line(),
            theme.brand_bar(min(width - LOGO_SIZE - 12, 44)),
            Text(str(paths.root), style=theme.DIM, no_wrap=True, overflow="ellipsis"),
            *host_lines(host),
        )
        if width >= LOGO_MIN_WIDTH:
            sprite = width >= NOVA_SPRITE_MIN_WIDTH
            nova_width = NOVA_TEXT_WIDTH + (nova.WIDTH + 1 if sprite else 0)
            grid = Table.grid(padding=(0, 2), expand=True)
            grid.add_column(width=LOGO_SIZE, no_wrap=True)
            grid.add_column(no_wrap=True, overflow="ellipsis", ratio=1)
            grid.add_column(width=nova_width, no_wrap=True)
            grid.add_row(
                logo.logo_text(LOGO_SIZE), lines, nova_block(ai, with_sprite=sprite)
            )
            body = grid
        else:
            body = lines
    return Panel(
        body,
        box=box.ROUNDED,
        border_style=theme.ACCENT,
        padding=(0, 2),
        width=width,
    )
