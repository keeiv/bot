"""The parts of the home screen: the status card, the menu, the log and the footer."""

from collections.abc import Sequence
from datetime import datetime

from rich import box
from rich.cells import cell_len
from rich.console import Group
from rich.console import RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.control_panel import launch
from src.control_panel import menu
from src.control_panel import theme
from src.control_panel.render.base import _width
from src.control_panel.render.base import NOTICE_MARKS
from src.control_panel.render.base import NOTICE_STYLES
from src.control_panel.render.base import SELECTED_BG
from src.control_panel.render.base import SPINNER
from src.control_panel.render.base import TIP
from src.control_panel.render.base import ViewState
from src.control_panel.state import BotStatus
from src.control_panel.state import format_duration
from src.control_panel.state import LogRecord
from src.control_panel.state import short_logger


# ── status card ───────────────────────────────────────────────────
def _status_line(status: BotStatus, now: datetime) -> Text:
    line = Text()
    if status.state == "running":
        line.append("● 運行中", style=f"bold {theme.OK}")
        parts = [("PID", str(status.pid))]
        if status.started_at:
            seconds = (now - status.started_at).total_seconds()
            parts.append(("已運行", format_duration(seconds)))
        if status.cpu_percent is not None:
            parts.append(("CPU", f"{status.cpu_percent:.0f}%"))
        if status.rss_mb is not None:
            parts.append(("記憶體", f"{status.rss_mb:.0f} MB"))
        if status.threads is not None:
            parts.append(("執行緒", str(status.threads)))
        for label, value in parts:
            line.append(f"   {label} ", style=theme.DIM)
            line.append(value, style=theme.TEXT)
        if not status.verified:
            line.append("   無法確認（權限不足）", style=theme.WARN)
    elif status.state == "stale":
        line.append("◌ 狀態不明", style=f"bold {theme.WARN}")
        line.append(
            f"   鎖定檔指向的 PID {status.pid} 已不是機器人（可直接啟動，會自動清除）",
            style=theme.MUTED,
        )
    else:
        line.append("○ 已停止", style=f"bold {theme.MUTED}")
        line.append("   機器人目前沒有在執行", style=theme.DIM)
    return line


def _message_line(state: ViewState) -> Text:
    line = Text(no_wrap=True, overflow="ellipsis")
    if state.confirm:
        line.append("? ", style=f"bold {theme.WARN}")
        line.append(state.confirm, style=f"bold {theme.TEXT}")
        line.append("   Y 確定 · 其他鍵取消", style=theme.MUTED)
    elif state.busy:
        frame = SPINNER[state.spinner % len(SPINNER)]
        line.append(f"{frame} ", style=f"bold {theme.ACCENT}")
        line.append(state.busy, style=theme.TEXT)
    elif state.notice:
        colour = NOTICE_STYLES[state.notice.kind]
        line.append(f"{NOTICE_MARKS[state.notice.kind]} ", style=f"bold {colour}")
        line.append(state.notice.text, style=colour)
    else:
        line.append(TIP, style=theme.DIM)
    return line


def _health_line(state: ViewState) -> Text:
    """Database, memory and recent trouble: what the process line cannot tell."""
    line = Text(no_wrap=True, overflow="ellipsis")
    status = state.database
    if not state.db_enabled:
        line.append("○ 資料庫 JSON 模式", style=theme.DIM)
    elif status is None:
        line.append("◌ 資料庫 檢查中…", style=theme.DIM)
    elif status.state == "ready":
        line.append("● 資料庫 連線正常", style=f"bold {theme.OK}")
    elif status.state == "down":
        line.append("✗ 資料庫 沒有執行", style=f"bold {theme.ERR}")
        line.append("  按 M 啟動", style=theme.MUTED)
    else:
        line.append("! 資料庫 無法登入", style=f"bold {theme.WARN}")
        line.append(f"  {status.detail}", style=theme.MUTED)
    if state.memory_percent is not None:
        high = state.memory_percent >= launch.MEMORY_WARN_PERCENT
        line.append("   記憶體 ", style=theme.DIM)
        line.append(
            f"{state.memory_percent:.0f}%",
            style=f"bold {theme.ERR}" if high else theme.TEXT,
        )
    line.append("   近 5 分鐘 ", style=theme.DIM)
    if state.errors:
        line.append(f"{state.errors} 個錯誤", style=f"bold {theme.ERR}")
        line.append(" · ", style=theme.DIM)
    if state.warnings:
        line.append(f"{state.warnings} 個警告", style=f"bold {theme.WARN}")
    elif not state.errors:
        line.append("沒有警告", style=theme.DIM)
    return line


def status_card(state: ViewState) -> Panel:
    colour = {"running": theme.OK, "stale": theme.WARN}.get(
        state.status.state, theme.BORDER
    )
    return Panel(
        Group(
            _status_line(state.status, state.now),
            _health_line(state),
            _message_line(state),
        ),
        box=box.ROUNDED,
        border_style=colour,
        padding=(0, 2),
        width=_width(state.width),
    )


# ── menu ──────────────────────────────────────────────────────────
def _menu_cell(
    column: menu.MenuColumn, selected: menu.MenuItem, cell_width: int, height: int
) -> Text:
    cell = Text(no_wrap=True, overflow="crop")
    cell.append(f"  {column.title}\n", style=f"bold {column.colour}")
    for item in column.items:
        chosen = item is selected
        pointer = "❯ " if chosen else "  "
        row = Text(no_wrap=True)
        row.append(pointer, style=f"bold {column.colour}")
        row.append(f"{item.key.upper()}", style=f"bold {column.colour}")
        row.append("  ")
        row.append(
            item.label,
            style=f"bold {theme.TEXT}" if chosen else theme.MUTED,
        )
        padding = max(cell_width - cell_len(row.plain), 0)
        row.append(" " * padding)
        if chosen:
            row.stylize(f"on {SELECTED_BG}")
        cell.append_text(row)
        cell.append("\n")
    for _ in range(height - len(column.items)):
        cell.append("\n")
    return cell


def menu_block(selected: menu.MenuItem, width: int) -> Group:
    width = _width(width)
    height = max(len(column.items) for column in menu.COLUMNS)
    if width >= 96:
        gap = 3
        cell_width = (width - gap * (len(menu.COLUMNS) - 1) - 2) // len(menu.COLUMNS)
        grid = Table.grid(padding=(0, gap), expand=False)
        for _ in menu.COLUMNS:
            grid.add_column(width=cell_width, no_wrap=True)
        grid.add_row(
            *(
                _menu_cell(column, selected, cell_width, height)
                for column in menu.COLUMNS
            )
        )
        body: RenderableType = grid
    else:
        body = Group(
            *(_menu_cell(column, selected, width - 2, 0) for column in menu.COLUMNS)
        )
    hint = Text(no_wrap=True, overflow="ellipsis")
    hint.append("  ❯ ", style=f"bold {menu.column_of(selected).colour}")
    hint.append(selected.hint, style=theme.MUTED)
    return Group(body, hint)


# ── logs ──────────────────────────────────────────────────────────
def log_line(record: LogRecord) -> Text:
    line = Text(no_wrap=True, overflow="ellipsis")
    line.append(f"{record.time}  ", style=theme.DIM)
    line.append(
        f"{theme.LEVEL_TAGS.get(record.level, record.level):<5}  ",
        style=theme.LEVEL_STYLES.get(record.level, theme.MUTED),
    )
    line.append(f"{short_logger(record.logger)}  ", style=theme.ROSE)
    if record.count > 1:
        line.append(f"×{record.count}  ", style=f"bold {theme.ACCENT}")
    line.append(
        record.message,
        style=theme.TEXT if record.level in ("ERROR", "CRITICAL") else theme.MUTED,
    )
    if record.extra_lines:
        line.append(f"  (+{record.extra_lines} 行)", style=theme.DIM)
    return line


def logs_panel(
    records: Sequence[LogRecord], rows: int, width: int, title: str = "日誌"
) -> Panel:
    rows = max(rows, 1)
    lines = [log_line(record) for record in records[-rows:]]
    if not lines:
        lines = [Text("還沒有日誌", style=theme.DIM)]
    lines += [Text("")] * (rows - len(lines))
    return Panel(
        Group(*lines),
        title=Text(f" {title} ", style=f"bold {theme.TEXT}"),
        title_align="left",
        box=box.ROUNDED,
        border_style=theme.BORDER,
        padding=(0, 1),
        width=_width(width),
    )


# ── footer ────────────────────────────────────────────────────────
def footer(now: datetime, hint: str, width: int) -> Table:
    grid = Table.grid(expand=False)
    width = _width(width)
    clock = now.strftime("%H:%M:%S")
    grid.add_column(width=width - len(clock) - 2, no_wrap=True, overflow="ellipsis")
    grid.add_column(justify="right", width=len(clock) + 2)
    grid.add_row(
        Text(f" {hint}", style=theme.DIM),
        Text(clock, style=theme.DIM),
    )
    return grid
