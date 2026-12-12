"""Listing, reading and writing the stored documents."""

from datetime import datetime
import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from src.control_panel import labels
from src.control_panel.data_browser.values import _write_pretty
from src.control_panel.data_browser.values import BACKUP_FOLDER
from src.control_panel.data_browser.values import Conflict
from src.control_panel.data_browser.values import DocInfo
from src.control_panel.data_browser.values import SKIPPED_FOLDERS
from src.control_panel.data_browser.values import SKIPPED_PREFIXES
from src.utils.document_store import canonical
from src.utils.document_store import connect_mysql
from src.utils.document_store import read_document
from src.utils.document_store import using_mysql
from src.utils.document_store import write_document


class Store:
    """The bot's documents, read and written through the bot's own storage code."""

    def __init__(self, root: Path) -> None:
        self.root = root
        # The panel runs as its own process: give it the settings the bot uses.
        load_dotenv(root / ".env", override=False)
        os.environ.setdefault("STORAGE_ROOT", str(root))

    @property
    def mysql(self) -> bool:
        return using_mysql()

    def _sizes(self, prefix: str = "") -> list[tuple[str, int]]:
        if self.mysql:
            with connect_mysql() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT path, CHAR_LENGTH(payload) FROM documents "
                        "WHERE path LIKE %s ORDER BY path",
                        (prefix + "%",),
                    )
                    return [(str(path), int(size)) for path, size in cursor.fetchall()]
        rows = []
        for file in sorted((self.root / "data").rglob("*.json")):
            parts = file.relative_to(self.root).parts
            if SKIPPED_FOLDERS & set(parts) or file.name.startswith(SKIPPED_PREFIXES):
                continue
            path = "/".join(parts)
            if path.startswith(prefix):
                rows.append((path, file.stat().st_size))
        return rows

    def documents(self) -> list[DocInfo]:
        """Every document; the companions' files gathered into one entry at the end."""
        rows = self._sizes()
        pets = [row for row in rows if row[0].startswith(labels.PET_FOLDER)]
        docs = [
            DocInfo(path, labels.document_label(path), size)
            for path, size in rows
            if not path.startswith(labels.PET_FOLDER)
        ]
        # The bot's own documents first, then unknown ones, then leftovers.
        docs.sort(
            key=lambda doc: (
                labels.is_unused(doc.path),
                not labels.is_named_document(doc.path),
                doc.label,
            )
        )
        if pets:
            docs.append(
                DocInfo(
                    labels.PET_FOLDER,
                    f"夥伴（{len(pets)} 份）",
                    sum(size for _, size in pets),
                    folder=True,
                )
            )
        return docs

    def pets(self) -> list[DocInfo]:
        return [
            DocInfo(path, labels.document_label(path), size)
            for path, size in self._sizes(labels.PET_FOLDER)
        ]

    def read(self, path: str) -> Any:
        return read_document(self.root / path)

    def write(self, path: str, data: Any, expected: Any) -> Path:
        """Write ``data`` if the stored document still equals ``expected``.

        Returns where the previous version was saved.
        """
        current = self.read(path)
        if canonical(current) != canonical(expected):
            raise Conflict(path)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.root / BACKUP_FOLDER / stamp / path
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_text(
            json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        target = self.root / path
        if not self.mysql and "\n" in target.read_text(encoding="utf-8-sig"):
            _write_pretty(target, data)
        else:
            write_document(target, data)
        return backup


# ── browsing ──────────────────────────────────────────────────────
