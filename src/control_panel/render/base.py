"""What every screen is drawn from: the view state, notices and the width."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.control_panel import theme
from src.control_panel.ai_usage import AiUsage
from src.control_panel.ai_usage import NO_USAGE
from src.control_panel.database import DbStatus
from src.control_panel.host import HostInfo
from src.control_panel.state import BotStatus
from src.control_panel.state import LogRecord
from src.control_panel.state import Paths

MAX_WIDTH = 120
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SELECTED_BG = "#2b2421"
TIP = "控制台關閉後，在獨立視窗執行的機器人仍會繼續運作"

NOTICE_STYLES = {
    "ok": theme.OK,
    "warn": theme.WARN,
    "err": theme.ERR,
    "info": theme.INFO,
}
NOTICE_MARKS = {"ok": "✓", "warn": "!", "err": "✗", "info": "i"}


@dataclass(frozen=True)
class Notice:
    kind: str  # "ok", "warn", "err" or "info"
    text: str


@dataclass(frozen=True)
class ViewState:
    paths: Paths
    status: BotStatus
    records: Sequence[LogRecord]
    selected: int
    now: datetime
    width: int
    height: int
    notice: Optional[Notice] = None
    busy: Optional[str] = None
    spinner: int = 0
    confirm: Optional[str] = None
    host: Optional[HostInfo] = None
    database: Optional[DbStatus] = None
    db_enabled: bool = False
    memory_percent: Optional[float] = None
    warnings: int = 0
    errors: int = 0
    ai: AiUsage = NO_USAGE


def _width(width: int) -> int:
    return max(min(width, MAX_WIDTH), 40)
