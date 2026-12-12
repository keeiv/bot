"""Pure drawing code: state in, rich renderables out. No input, no I/O."""

from rich.console import Group
from rich.console import RenderableType
from rich.text import Text

from src.control_panel import menu
from src.control_panel.render.base import _width
from src.control_panel.render.base import MAX_WIDTH
from src.control_panel.render.base import Notice
from src.control_panel.render.base import NOTICE_MARKS
from src.control_panel.render.base import NOTICE_STYLES
from src.control_panel.render.base import SELECTED_BG
from src.control_panel.render.base import SPINNER
from src.control_panel.render.base import TIP
from src.control_panel.render.base import ViewState
from src.control_panel.render.header import header
from src.control_panel.render.header import host_lines
from src.control_panel.render.header import LOGO_MIN_WIDTH
from src.control_panel.render.header import LOGO_SIZE
from src.control_panel.render.header import nova_block
from src.control_panel.render.header import nova_lines
from src.control_panel.render.header import NOVA_SPRITE_MIN_WIDTH
from src.control_panel.render.header import NOVA_TEXT_WIDTH
from src.control_panel.render.header import usage_bar
from src.control_panel.render.home import footer
from src.control_panel.render.home import log_line
from src.control_panel.render.home import logs_panel
from src.control_panel.render.home import menu_block
from src.control_panel.render.home import status_card
from src.control_panel.render.launch import launch_screen
from src.control_panel.render.launch import LOGO_ROW_SECONDS
from src.control_panel.render.launch import STEP_MARKS
from src.control_panel.render.pages import choice_page
from src.control_panel.render.pages import command_banner
from src.control_panel.render.pages import command_result
from src.control_panel.render.pages import guide_page
from src.control_panel.render.pages import host_page
from src.control_panel.render.pages import log_page
from src.control_panel.render.pages import page_title
from src.control_panel.render.pages import status_detail

DASHBOARD_HINT = "↑↓ 選擇   Enter 執行   或直接按選項前的字母／數字   Q 離開"


def dashboard(state: ViewState) -> Group:
    selected = menu.ITEMS[state.selected]
    wide = _width(state.width) >= 96
    tallest = max(len(c.items) for c in menu.COLUMNS)
    menu_rows = tallest + 2 if wide else sum(len(c.items) + 1 for c in menu.COLUMNS) + 1
    # header (6 + 2), status card (3 + 2), menu, blank line, footer, log border
    fixed = 8 + 5 + menu_rows + 1 + 1 + 2
    log_rows = state.height - fixed - 1
    parts: list[RenderableType] = [
        header(state.paths, state.width, state.host, detailed=True, ai=state.ai),
        status_card(state),
        menu_block(selected, state.width),
    ]
    # On a short terminal the log goes first; the footer's key hints stay.
    if log_rows >= 3:
        parts += [
            Text(""),
            logs_panel(state.records, log_rows, state.width, "日誌 · runtime.log"),
        ]
    parts.append(footer(state.now, DASHBOARD_HINT, state.width))
    return Group(*parts)


__all__ = [
    "DASHBOARD_HINT",
    "LOGO_MIN_WIDTH",
    "LOGO_ROW_SECONDS",
    "LOGO_SIZE",
    "MAX_WIDTH",
    "NOTICE_MARKS",
    "NOTICE_STYLES",
    "NOVA_SPRITE_MIN_WIDTH",
    "NOVA_TEXT_WIDTH",
    "Notice",
    "SELECTED_BG",
    "SPINNER",
    "STEP_MARKS",
    "TIP",
    "ViewState",
    "choice_page",
    "command_banner",
    "command_result",
    "dashboard",
    "footer",
    "guide_page",
    "header",
    "host_lines",
    "host_page",
    "launch_screen",
    "log_line",
    "log_page",
    "logs_panel",
    "menu_block",
    "nova_block",
    "nova_lines",
    "page_title",
    "status_card",
    "status_detail",
    "usage_bar",
]
