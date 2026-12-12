"""Which servers are locked down, kept across restarts."""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from src.services.anti_spam.constants import TZ_OFFSET
from src.utils.document_store import read_document
from src.utils.document_store import write_document


class LockdownStore:
    """Lockdowns in force and when each one ends."""

    def is_lockdown(self, guild_id: int) -> bool:
        """Whether a lockdown is on."""
        return self.lockdown_active.get(guild_id, False)

    def set_lockdown(self, guild_id: int, active: bool) -> None:
        """Set the lockdown state."""
        self.lockdown_active[guild_id] = active

    def load_lockdowns(
        self,
    ) -> Tuple[Dict[int, Dict[int, Optional[bool]]], set[int]]:
        """Read back the lockdowns from before a restart: each channel's original send permission, and servers not yet fully locked."""
        try:
            raw = read_document(self.LOCKDOWN_FILE)
        except FileNotFoundError:
            return {}, set()
        if not isinstance(raw, dict):
            raise TypeError("Lockdown records must be an object")
        states: Dict[int, Dict[int, Optional[bool]]] = {}
        unfinished: set[int] = set()
        for guild, record in raw.items():
            states[int(guild)] = {
                int(channel): value for channel, value in record["channels"].items()
            }
            if record.get("until") is not None:
                self.lockdown_until[int(guild)] = float(record["until"])
            if not record.get("complete"):
                unfinished.add(int(guild))
            self.lockdown_active[int(guild)] = True
        return states, unfinished

    def save_lockdown(
        self,
        guild_id: int,
        channels: Dict[int, Optional[bool]] | None,
        complete: bool = False,
    ) -> None:
        """Note a server's lockdown record (channels of None removes it)."""
        with self._settings_lock:
            try:
                raw = read_document(self.LOCKDOWN_FILE)
            except FileNotFoundError:
                raw = {}
            if not isinstance(raw, dict):
                raise TypeError("Lockdown records must be an object")
            if channels is None:
                raw.pop(str(guild_id), None)
            else:
                raw[str(guild_id)] = {
                    "channels": {str(k): v for k, v in channels.items()},
                    "complete": complete,
                    # when it lifts itself; None waits for /anti_spam lockdown_off
                    "until": self.lockdown_until.get(guild_id),
                }
            write_document(self.LOCKDOWN_FILE, raw)

    def save_lockdown_until(self, guild_id: int, until: Optional[float]) -> None:
        """Update when the lockdown lifts itself (an existing lockdown record is rewritten too)."""
        with self._settings_lock:
            if until is None:
                self.lockdown_until.pop(guild_id, None)
            else:
                self.lockdown_until[guild_id] = until
            try:
                raw = read_document(self.LOCKDOWN_FILE)
            except FileNotFoundError:
                return
            if not isinstance(raw, dict):
                raise TypeError("Lockdown records must be an object")
            if str(guild_id) in raw:
                raw[str(guild_id)]["until"] = until
                write_document(self.LOCKDOWN_FILE, raw)

    def due_lockdowns(self, now: Optional[float] = None) -> List[int]:
        """Servers whose lockdown is due to lift."""
        now = now if now is not None else datetime.now(TZ_OFFSET).timestamp()
        return [
            g
            for g, until in self.lockdown_until.items()
            if until <= now and self.is_lockdown(g)
        ]
