"""Drawing the browser: the list, the edit card and the line that confirms a change."""

from datetime import datetime
import re
from typing import Any, TYPE_CHECKING

from rich import box
from rich.console import Group
from rich.console import RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.control_panel import labels
from src.control_panel import render
from src.control_panel import theme
from src.control_panel.data_browser.values import BACKUP_FOLDER
from src.control_panel.data_browser.values import describe
from src.control_panel.data_browser.values import Row
from src.control_panel.data_browser.values import type_name

if TYPE_CHECKING:
    from src.control_panel.data_browser import Browser

_NOTICE_STYLES = {
    "ok": theme.OK,
    "err": theme.ERR,
    "warn": theme.WARN,
    "info": theme.INFO,
}
_NUMBER = re.compile(r"-?\d[\d.]*(（.*）)?")


def _value_text(row: Row) -> Text:
    if row.kind == "doc" and labels.is_unused(row.key):
        return Text.assemble(("未使用  ", theme.WARN), (row.text, theme.DIM))
    if row.kind in ("doc", "folder", "secret"):
        return Text(row.text, style=theme.DIM)
    if row.kind in ("dict", "list"):
        return Text(f"▸ {row.text}", style=theme.ACCENT)
    if row.text in ("是", "否"):
        colour = theme.OK if row.text == "是" else theme.ERR
        return Text(row.text, style=f"bold {colour}")
    if row.text in ("（空）", "（空字串）"):
        return Text(row.text, style=theme.DIM)
    if _NUMBER.fullmatch(row.text):
        return Text(row.text, style=theme.INFO)
    return Text(row.text, style=theme.TEXT)


def _status_line(browser: "Browser") -> Text:
    line = Text()
    reason = browser.read_only()
    if reason:
        line.append("唯讀  ", style=f"bold {theme.WARN}")
        line.append(reason, style=theme.WARN)
    else:
        line.append("可修改  ", style=f"bold {theme.OK}")
        line.append(f"每次儲存前，舊版本會先備份到 {BACKUP_FOLDER}", style=theme.MUTED)
    if browser.notice:
        kind, message = browser.notice
        line.append("\n")
        line.append(message, style=_NOTICE_STYLES.get(kind, theme.TEXT))
    return line


def page(browser: "Browser", now: datetime, width: int, height: int) -> Group:
    """The browser screen: where you are, the rows, and the keys."""
    width = render._width(width)
    rows = browser.rows()
    visible = max(height - 11, 3)
    if browser.selected < browser.offset:
        browser.offset = browser.selected
    elif browser.selected >= browser.offset + visible:
        browser.offset = browser.selected - visible + 1

    title = render.page_title("資料庫管理", width)
    title.append(
        "   MySQL" if browser.store.mysql else "   JSON 相容模式", style=theme.DIM
    )

    crumbs = Text(no_wrap=True, overflow="ellipsis")
    trail = browser.breadcrumb()
    for index, crumb in enumerate(trail):
        if index:
            crumbs.append("  ›  ", style=theme.DIM)
        last = index == len(trail) - 1
        crumbs.append(crumb, style=f"bold {theme.TEXT}" if last else theme.MUTED)

    table = Table.grid(padding=(0, 2), expand=True)
    table.add_column(width=1, no_wrap=True)
    table.add_column(ratio=3, no_wrap=True, overflow="ellipsis")
    table.add_column(ratio=5, no_wrap=True, overflow="ellipsis")
    table.add_column(ratio=2, no_wrap=True, overflow="ellipsis", justify="right")
    for index in range(browser.offset, min(len(rows), browser.offset + visible)):
        row = rows[index]
        chosen = index == browser.selected
        marker = Text("❯", style=f"bold {theme.ACCENT}") if chosen else Text(" ")
        if chosen:
            label_style = f"bold {theme.TEXT}"
        elif row.kind == "secret" or (row.kind == "doc" and labels.is_unused(row.key)):
            label_style = theme.DIM
        elif row.editable:
            label_style = theme.MUTED
        else:
            label_style = theme.ACCENT
        english = row.english if row.english != row.label else ""
        table.add_row(
            marker,
            Text(f"[{row.label}]", style=label_style),
            _value_text(row),
            Text(english, style=theme.DIM),
        )
    if not rows:
        table.add_row("", Text("（這裡是空的）", style=theme.DIM), "", "")

    body: list[RenderableType] = [table]
    if len(rows) > visible:
        end = min(len(rows), browser.offset + visible)
        body.append(
            Text(
                f"{browser.offset + 1}–{end} / {len(rows)}",
                style=theme.DIM,
                justify="right",
            )
        )

    if browser.in_document:
        hint = "↑↓ 選擇   Enter 展開   E 修改   ← / Esc 上一層   R 重新讀取   Q 離開"
    else:
        hint = "↑↓ 選擇   Enter 開啟   ← / Esc 上一層   R 重新整理   Q 離開"
    return Group(
        title,
        Text(""),
        crumbs,
        Panel(
            Group(*body),
            box=box.ROUNDED,
            border_style=theme.BORDER,
            padding=(0, 1),
            width=width,
        ),
        _status_line(browser),
        render.footer(now, hint, width),
    )


_INPUT_HINTS = {
    "是／否": "輸入「是」或「否」",
    "整數": "輸入整數，例如 30",
    "數字": "輸入數字，例如 1.5",
    "空值": "輸入數字、是／否或文字；輸入「空」保持空值",
    "文字": '直接輸入文字；輸入 "" 代表空字串',
}


def edit_card(browser: "Browser", row: Row, current: Any, width: int) -> Panel:
    """What is about to change, shown above the input prompt."""
    facts = Table.grid(padding=(0, 3))
    facts.add_column(style=theme.DIM, no_wrap=True)
    facts.add_column(style=theme.TEXT, overflow="fold")
    facts.add_row("位置", "  ›  ".join(browser.breadcrumb()))
    facts.add_row(
        "欄位",
        Text.assemble(
            (f"[{row.label}]", f"bold {theme.ACCENT}"), "  ", (row.english, theme.DIM)
        ),
    )
    facts.add_row("目前的值", Text(describe(row.key, current), style=theme.INFO))
    facts.add_row("輸入方式", Text(_INPUT_HINTS[type_name(current)], style=theme.MUTED))
    facts.add_row("取消", Text("什麼都不輸入，直接按 Enter", style=theme.MUTED))
    return Panel(
        facts,
        title=Text(" 修改欄位 ", style=f"bold {theme.TEXT}"),
        title_align="left",
        box=box.ROUNDED,
        border_style=theme.ACCENT,
        padding=(1, 2),
        width=render._width(width),
    )


def change_line(row: Row, before: Any, after: Any) -> Text:
    """The old value and the new one, shown before the final yes or no."""
    line = Text()
    line.append(f"[{row.label}]  ", style=f"bold {theme.TEXT}")
    line.append(describe(row.key, before), style=theme.MUTED)
    line.append("  →  ", style=theme.DIM)
    line.append(describe(row.key, after), style=f"bold {theme.ACCENT}")
    return line
