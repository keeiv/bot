"""Browse and edit the bot's stored documents, with Chinese names for every field.

The browser reads documents the way the bot does (``read_document``), so it
sees MySQL in MySQL mode and the JSON files in JSON mode. Writing is careful:

* only while the bot is stopped, because its services cache documents and
  would overwrite an edit made underneath them;
* only if the document has not changed since it was opened;
* only after a copy of the current version is saved under
  ``data/backups/data-browser``;
* never for fields that hold credentials, which are shown masked.
"""

from typing import Any, Callable, Optional

from src.control_panel import labels
from src.control_panel.data_browser.store import Store
from src.control_panel.data_browser.values import _size
from src.control_panel.data_browser.values import BACKUP_FOLDER
from src.control_panel.data_browser.values import Conflict
from src.control_panel.data_browser.values import describe
from src.control_panel.data_browser.values import DocInfo
from src.control_panel.data_browser.values import MAX_TEXT
from src.control_panel.data_browser.values import parse_value
from src.control_panel.data_browser.values import read_only_reason
from src.control_panel.data_browser.values import ReadOnly
from src.control_panel.data_browser.values import Row
from src.control_panel.data_browser.values import set_at
from src.control_panel.data_browser.values import SKIPPED_FOLDERS
from src.control_panel.data_browser.values import SKIPPED_PREFIXES
from src.control_panel.data_browser.values import TIME_KEY
from src.control_panel.data_browser.values import type_name
from src.control_panel.data_browser.view import change_line
from src.control_panel.data_browser.view import edit_card
from src.control_panel.data_browser.view import page


class Browser:
    """Where the user is: the document list, the companions' folder, or inside one."""

    def __init__(self, store: Store, read_only: Callable[[], Optional[str]]) -> None:
        self.store = store
        self.read_only = read_only
        self.docs: list[DocInfo] = []
        self.folder: Optional[DocInfo] = None
        self.folder_docs: list[DocInfo] = []
        self.doc: Optional[DocInfo] = None
        self.data: Any = None
        self.trail: list[Any] = []
        self.selected = 0
        self.offset = 0
        self.notice: Optional[tuple[str, str]] = None
        self._positions: list[int] = []

    def load(self) -> None:
        self.docs = self.store.documents()

    @property
    def in_document(self) -> bool:
        return self.doc is not None

    def node(self) -> Any:
        node = self.data
        for key in self.trail:
            node = node[key]
        return node

    def _secret_here(self) -> bool:
        return any(
            isinstance(key, str) and labels.is_sensitive(key) for key in self.trail
        )

    def _parent_name(self) -> Optional[str]:
        return next((k for k in reversed(self.trail) if isinstance(k, str)), None)

    def breadcrumb(self) -> list[str]:
        crumbs = ["資料庫"]
        if self.folder is not None:
            crumbs.append(self.folder.label)
        if self.doc is not None:
            crumbs.append(self.doc.label)
            parent: Optional[str] = None
            for key in self.trail:
                if isinstance(key, int):
                    crumbs.append(f"第 {key + 1} 項")
                else:
                    crumbs.append(labels.field_label(key, parent, self.doc.path))
                    parent = key
        return crumbs

    def rows(self) -> list[Row]:
        if self.doc is None:
            docs = self.folder_docs if self.folder is not None else self.docs
            return [
                Row(
                    doc.path,
                    doc.label,
                    _size(doc.size),  # the right-hand column
                    "folder" if doc.folder else "doc",
                    doc.path,
                    False,
                )
                for doc in docs
            ]
        node = self.node()
        hidden = self._secret_here()
        parent = self._parent_name()
        if isinstance(node, dict):
            items = list(node.items())
        elif isinstance(node, list):
            items = list(enumerate(node))
        else:
            items = []
        rows = []
        for key, value in items:
            if isinstance(key, int):
                label, english = f"第 {key + 1} 項", ""
            else:
                label = labels.field_label(key, parent, self.doc.path)
                english = key
            if isinstance(value, dict):
                kind = "dict"
            elif isinstance(value, list):
                kind = "list"
            elif hidden or (isinstance(key, str) and labels.is_sensitive(key)):
                kind = "secret"
            else:
                kind = "value"
            text = "•••（已隱藏）" if kind == "secret" else describe(key, value)
            rows.append(Row(key, label, english, kind, text, kind == "value"))
        return rows

    def move(self, step: int) -> None:
        count = len(self.rows())
        if count:
            self.selected = (self.selected + step) % count

    def enter(self) -> None:
        rows = self.rows()
        if not rows:
            return
        row = rows[self.selected]
        if row.kind == "folder":
            folder = next(doc for doc in self.docs if doc.path == row.key)
            self.folder_docs = self.store.pets()
            self.folder = folder
            self._descend()
        elif row.kind == "doc":
            listed = self.folder_docs if self.folder is not None else self.docs
            doc = next(doc for doc in listed if doc.path == row.key)
            self.data = self.store.read(doc.path)
            self.doc = doc
            self.trail = []
            self._descend()
        elif row.kind in ("dict", "list"):
            self.trail.append(row.key)
            self._descend()
        elif row.kind == "secret":
            self.notice = ("info", "這個欄位存放憑證，不顯示也不能在這裡修改")
        else:
            self.notice = ("info", "這是單一的值，按 E 修改")

    def back(self) -> bool:
        """Go up one level; False when already at the top."""
        if self.doc is not None and self.trail:
            self.trail.pop()
        elif self.doc is not None:
            self.doc = None
            self.data = None
        elif self.folder is not None:
            self.folder = None
            self.folder_docs = []
        else:
            return False
        self.selected = self._positions.pop() if self._positions else 0
        self.offset = 0
        return True

    def _descend(self) -> None:
        self._positions.append(self.selected)
        self.selected = 0
        self.offset = 0

    def reload(self) -> None:
        if self.doc is not None:
            self.data = self.store.read(self.doc.path)
            # The shape may have changed: keep only the part of the trail that exists.
            node, kept = self.data, []
            for key in self.trail:
                try:
                    node = node[key]
                except (KeyError, IndexError, TypeError):
                    break
                kept.append(key)
            dropped = len(self.trail) - len(kept)
            if dropped:
                del self._positions[-dropped:]
            self.trail = kept
        elif self.folder is not None:
            self.folder_docs = self.store.pets()
        else:
            self.load()
        self.selected = min(self.selected, max(len(self.rows()) - 1, 0))

    def edit_target(self) -> Optional[Row]:
        rows = self.rows()
        if not self.in_document or not rows:
            return None
        row = rows[self.selected]
        return row if row.editable else None

    def apply(self, row: Row, value: Any) -> str:
        """Write one changed value; returns where the old version was saved."""
        if self.doc is None:
            raise ReadOnly("沒有開啟中的文件")
        reason = self.read_only()
        if reason:
            raise ReadOnly(reason)
        updated = set_at(self.data, [*self.trail, row.key], value)
        backup = self.store.write(self.doc.path, updated, self.data)
        self.data = updated
        return backup.relative_to(self.store.root).as_posix()

    def on_key(self, key: str) -> bool:
        """Handle a browsing key; False means leave the browser."""
        self.notice = None
        if key in ("up", "down"):
            self.move(-1 if key == "up" else 1)
        elif key in ("enter", "right"):
            self.enter()
        elif key in ("esc", "left", "\x08"):
            return self.back()
        elif key == "r":
            self.reload()
            self.notice = ("ok", "已重新讀取")
        return True


# ── screen ────────────────────────────────────────────────────────

__all__ = [
    "BACKUP_FOLDER",
    "Browser",
    "Conflict",
    "DocInfo",
    "MAX_TEXT",
    "ReadOnly",
    "Row",
    "SKIPPED_FOLDERS",
    "SKIPPED_PREFIXES",
    "Store",
    "TIME_KEY",
    "change_line",
    "describe",
    "edit_card",
    "page",
    "parse_value",
    "read_only_reason",
    "set_at",
    "type_name",
]
