"""A day-by-day count of how the AI command-line tools were used."""

from datetime import date
import json
import os
from pathlib import Path
import time
from typing import Any, Optional

from src.services.ai_cli.base import DOWN_SECONDS
from src.services.ai_cli.base import PROVIDERS
from src.services.ai_cli.base import USAGE_FILE


class UsageLog:
    """Today's use of each model, kept in a small JSON file the panel reads.

    Layout::

        {"date": "2026-11-04",
         "providers": {"claude": {"installed": true, "model": "haiku",
                                  "calls": 3, "failures": 1, "tokens": 51234,
                                  "down_until": 1793836800.0}}}

    ``down_until`` is wall-clock time (seconds); the counters restart each day.
    Writing never raises: the panel's numbers must not break a reply.
    """

    def __init__(self, path: str = USAGE_FILE, today=date.today, now=time.time):
        self.path = Path(path)
        self._today = today
        self._now = now
        self._data: Optional[dict[str, Any]] = None

    def _load(self) -> dict[str, Any]:
        if self._data is None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            self._data = data if isinstance(data, dict) else {}
        today = self._today().isoformat()
        same_day = self._data.get("date") == today
        old = self._data.get("providers")
        old = old if isinstance(old, dict) else {}
        providers = {}
        for name in PROVIDERS:
            entry = old.get(name)
            entry = entry if isinstance(entry, dict) else {}

            def number(key: str, kind: type, entry=entry) -> Any:
                # counters restart each day; a damaged value starts over too
                value = entry.get(key)
                return value if same_day and type(value) is kind else kind()

            providers[name] = {
                "installed": entry.get("installed") is True,
                "model": (
                    entry.get("model") if isinstance(entry.get("model"), str) else ""
                ),
                "calls": number("calls", int),
                "failures": number("failures", int),
                "tokens": number("tokens", int),
                "down_until": number("down_until", float),
            }
        self._data = {"date": today, "providers": providers}
        return self._data

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._data), encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            pass

    def installed(self, found: dict[str, bool]) -> None:
        data = self._load()
        for name, present in found.items():
            data["providers"][name]["installed"] = present
        self._save()

    def record(self, provider: str, model: str, tokens: int, ok: bool) -> None:
        entry = self._load()["providers"][provider]
        entry["installed"] = True
        entry["model"] = model
        entry["calls"] += 1
        entry["tokens"] += max(tokens, 0)
        if ok:
            entry["down_until"] = 0.0
        else:
            entry["failures"] += 1
            entry["down_until"] = self._now() + DOWN_SECONDS
        self._save()
