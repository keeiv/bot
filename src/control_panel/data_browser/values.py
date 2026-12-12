"""What a stored document looks like to the browser, and turning typed text into values."""

import copy
from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Optional

from src.control_panel.state import BotStatus

BACKUP_FOLDER = "data/backups/data-browser"
# Under data/: tool caches, generated art and backups, not the bot's records.
SKIPPED_FOLDERS = frozenset({"ai", "art", "cache", "worker-packages", "backups"})
SKIPPED_PREFIXES = (".", "models_cache", "auth", "policy")
MAX_TEXT = 80
TIME_KEY = re.compile(r"(_at|_time|time|until|born|start)$")


class Conflict(Exception):
    """The document changed after it was opened; nothing was written."""


class ReadOnly(Exception):
    """Writing is not allowed right now; the message says why."""


@dataclass(frozen=True)
class DocInfo:
    path: str  # relative to the project, as the bot names it
    label: str
    size: int
    folder: bool = False  # the companion files, gathered into one entry


@dataclass(frozen=True)
class Row:
    key: Any  # the dict key, the list index or the document path
    label: str
    english: str
    kind: str  # "doc", "folder", "dict", "list", "value" or "secret"
    text: str
    editable: bool


def read_only_reason(status: BotStatus) -> Optional[str]:
    """Why edits are refused for this bot status, or None when they are allowed."""
    if status.state == "running":
        return "機器人執行中，只能瀏覽。要修改請先停止機器人，否則會被它的快取蓋回去。"
    if status.state != "stopped":
        return "機器人狀態不明，先只能瀏覽。確認機器人已停止後再修改。"
    return None


# ── values ────────────────────────────────────────────────────────


def _clock(value: float) -> str:
    seconds = value / 1000 if value > 1e12 else value
    try:
        return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""


def _size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / 1024 / 1024:.1f} MB"


def describe(key: Any, value: Any) -> str:
    """How a stored value reads on screen."""
    if isinstance(value, bool):
        return "是" if value else "否"
    if value is None:
        return "（空）"
    if isinstance(value, (int, float)):
        text = f"{value}"
        if isinstance(key, str) and TIME_KEY.search(key) and value > 1e9:
            when = _clock(float(value))
            if when:
                text += f"（{when}）"
        return text
    if isinstance(value, dict):
        return f"{len(value)} 個欄位"
    if isinstance(value, list):
        return f"{len(value)} 項"
    text = str(value).replace("\r", "").replace("\n", " ⏎ ")
    if text == "":
        return "（空字串）"
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + "…"


def type_name(value: Any) -> str:
    if isinstance(value, bool):
        return "是／否"
    if isinstance(value, int):
        return "整數"
    if isinstance(value, float):
        return "數字"
    if value is None:
        return "空值"
    return "文字"


_TRUE = {"是", "true", "yes", "y", "1", "on", "開", "啟用"}
_FALSE = {"否", "false", "no", "n", "0", "off", "關", "停用"}


def parse_value(text: str, original: Any) -> Any:
    """Read what was typed as the same kind of value the field already holds."""
    raw = text.strip()
    if isinstance(original, bool):
        if raw.lower() in _TRUE:
            return True
        if raw.lower() in _FALSE:
            return False
        raise ValueError("請輸入「是」或「否」")
    if isinstance(original, int):
        try:
            return int(raw.replace(",", ""))
        except ValueError:
            raise ValueError("請輸入整數") from None
    if isinstance(original, float):
        try:
            return float(raw.replace(",", ""))
        except ValueError:
            raise ValueError("請輸入數字") from None
    if original is None:
        if raw in ("空", "null", "None"):
            return None
        if raw in ("是", "否"):
            return raw == "是"
        try:
            value = json.loads(raw)
        except ValueError:
            return text
        return value if isinstance(value, (bool, int, float, str)) else text
    if raw == '""':
        return ""
    return text


def set_at(data: Any, trail: list[Any], value: Any) -> Any:
    """A copy of ``data`` with the value at ``trail`` replaced."""
    result = copy.deepcopy(data)
    node = result
    for key in trail[:-1]:
        node = node[key]
    node[trail[-1]] = value
    return result


# ── storage ───────────────────────────────────────────────────────


def _write_pretty(target: Path, data: Any) -> None:
    """Keep a hand-readable JSON file hand-readable; replaced in one step."""
    fd, temporary = tempfile.mkstemp(
        dir=target.parent, prefix=target.name, suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
