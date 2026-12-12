"""The screens behind the menu: status, guide, log, choices, command results and the host."""

from collections.abc import Sequence
from datetime import datetime
import platform
from typing import Optional

from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.control_panel import menu
from src.control_panel import theme
from src.control_panel.host import HostInfo
from src.control_panel.render.base import _width
from src.control_panel.render.header import header
from src.control_panel.render.home import footer
from src.control_panel.render.home import logs_panel
from src.control_panel.state import BotStatus
from src.control_panel.state import format_duration
from src.control_panel.state import LogRecord
from src.control_panel.state import Paths


# ── other pages ───────────────────────────────────────────────────
def page_title(title: str, width: int) -> Text:
    line = Text()
    line.append("✻  ", style=f"bold {theme.ACCENT}")
    line.append(title, style=f"bold {theme.TEXT}")
    return line


def status_detail(status: BotStatus, paths: Paths, now: datetime, width: int) -> Group:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=theme.DIM, no_wrap=True)
    table.add_column(style=theme.TEXT, overflow="fold")
    names = {
        "running": ("運行中", theme.OK),
        "stale": ("狀態不明（鎖定檔過期）", theme.WARN),
        "stopped": ("已停止", theme.MUTED),
    }
    label, colour = names[status.state]
    table.add_row("狀態", Text(label, style=f"bold {colour}"))
    table.add_row("PID", str(status.pid) if status.pid else "—")
    if status.started_at:
        table.add_row("啟動時間", status.started_at.strftime("%Y-%m-%d %H:%M:%S"))
        table.add_row(
            "已運行", format_duration((now - status.started_at).total_seconds())
        )
    if status.cpu_percent is not None:
        table.add_row("CPU", f"{status.cpu_percent:.1f}%")
    if status.rss_mb is not None:
        table.add_row("記憶體", f"{status.rss_mb:.0f} MB")
    if status.threads is not None:
        table.add_row("執行緒", str(status.threads))
    if status.cmdline:
        table.add_row("指令列", status.cmdline)
    table.add_row("Python", paths.python)
    table.add_row("鎖定檔", str(paths.lock))
    table.add_row("日誌", str(paths.runtime_log))
    return Group(
        header(paths, width),
        Panel(
            table,
            title=Text(" 詳細狀態 ", style=f"bold {theme.TEXT}"),
            title_align="left",
            box=box.ROUNDED,
            border_style=theme.OK if status.state == "running" else theme.BORDER,
            padding=(1, 2),
            width=_width(width),
        ),
        footer(now, "任意鍵返回", width),
    )


def guide_page(paths: Paths, now: datetime, width: int) -> Group:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=f"bold {theme.ACCENT}", no_wrap=True)
    table.add_column(style=theme.TEXT)
    for command, text in menu.GUIDE_LINES:
        table.add_row(command, text)
    note = Text(
        "開發者指令在 Discord 裡執行，只有列在 src/config/constants.py 的 "
        "DEVELOPER_IDS 的帳號能使用。\n想在本機檢查 Cog，可用選單的 9。",
        style=theme.MUTED,
    )
    return Group(
        header(paths, width),
        Panel(
            Group(table, Text(""), note),
            title=Text(" 開發者指令 ", style=f"bold {theme.TEXT}"),
            title_align="left",
            box=box.ROUNDED,
            border_style=theme.BORDER,
            padding=(1, 2),
            width=_width(width),
        ),
        footer(now, "任意鍵返回", width),
    )


def log_page(
    records: Sequence[LogRecord],
    only_warnings: bool,
    paths: Paths,
    now: datetime,
    width: int,
    height: int,
) -> Group:
    rows = max(height - 5, 3)
    mode = "警告以上" if only_warnings else "全部"
    return Group(
        page_title(f"即時日誌 · {mode}", width),
        logs_panel(records, rows, width, str(paths.runtime_log)),
        footer(now, "W 切換只看警告以上   O 開啟日誌資料夾   Q 返回", width),
    )


def choice_page(
    title: str,
    choices: Sequence[menu.Choice],
    selected: int,
    paths: Paths,
    now: datetime,
    width: int,
) -> Group:
    body = Text()
    for index, choice in enumerate(choices):
        chosen = index == selected
        body.append("❯ " if chosen else "  ", style=f"bold {theme.ACCENT}")
        body.append(choice.key.upper(), style=f"bold {theme.ACCENT}")
        body.append("  ")
        body.append(choice.label, style=f"bold {theme.TEXT}" if chosen else theme.MUTED)
        body.append("\n")
    return Group(
        header(paths, width),
        Panel(
            body,
            title=Text(f" {title} ", style=f"bold {theme.TEXT}"),
            title_align="left",
            box=box.ROUNDED,
            border_style=theme.BORDER,
            padding=(1, 2),
            width=_width(width),
        ),
        footer(now, "↑↓ 選擇   Enter 執行   Q 返回", width),
    )


def command_banner(title: str, argv: Sequence[str], width: int) -> Group:
    shown = " ".join(argv)
    return Group(
        Text(""),
        Text.assemble(("✻  ", f"bold {theme.ACCENT}"), (title, f"bold {theme.TEXT}")),
        Text(f"   $ {shown}", style=theme.DIM, no_wrap=True, overflow="ellipsis"),
        theme.brand_bar(_width(width) - 2),
        Text(""),
    )


def command_result(code: int, seconds: float) -> Text:
    line = Text()
    if code == 0:
        line.append("\n✓ 完成", style=f"bold {theme.OK}")
    else:
        line.append(f"\n✗ 失敗（結束碼 {code}）", style=f"bold {theme.ERR}")
    line.append(f"   用時 {format_duration(seconds)}", style=theme.DIM)
    return line


def host_page(
    host: Optional[HostInfo],
    paths: Paths,
    now: datetime,
    width: int,
    *,
    memory_percent: Optional[float] = None,
) -> Group:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=theme.DIM, no_wrap=True)
    table.add_column(style=theme.TEXT, overflow="fold")
    if host is None:
        table.add_row("狀態", "正在讀取硬體資訊…")
    else:
        table.add_row("主機型號", host.model_line)
        if host.board and host.board != host.machine:
            table.add_row("主機板", host.board)
        table.add_row("處理器", host.cpu or "—")
        if host.cores:
            table.add_row("核心／執行緒", f"{host.cores} 核心 · {host.threads} 執行緒")
        table.add_row("顯示卡", "\n".join(host.gpus) if host.gpus else "未偵測到")
        memory = f"{host.memory_gb:.1f} GB"
        if memory_percent is not None:
            memory += f"（已使用 {memory_percent:.0f}%）"
        table.add_row("記憶體", memory)
        table.add_row("作業系統", host.os_name)
    table.add_row("Python", f"{platform.python_version()} · {paths.python}")
    return Group(
        header(paths, width),
        Panel(
            table,
            title=Text(" 主機資訊 ", style=f"bold {theme.TEXT}"),
            title_align="left",
            box=box.ROUNDED,
            border_style=theme.BORDER,
            padding=(1, 2),
            width=_width(width),
        ),
        footer(now, "任意鍵返回", width),
    )
