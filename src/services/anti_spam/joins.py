"""Checks on members joining and on destructive moderator actions."""

from collections import Counter
from datetime import datetime
from functools import partial
from typing import Any, Callable, List, Optional, Tuple

from src.services.anti_spam.constants import DETECT_NEW_ACCOUNT
from src.services.anti_spam.constants import DETECT_NUKE
from src.services.anti_spam.constants import DETECT_RAID
from src.services.anti_spam.constants import RAIDERS_LIMIT
from src.services.anti_spam.constants import TZ_OFFSET
from src.services.anti_spam.matching import Evidence
from src.services.anti_spam.presentation import nuke_kind_name
from src.services.anti_spam.presentation import raid_member_action
from src.utils.document_store import read_document
from src.utils.document_store import write_document
from src.utils.i18n import text as tx


class JoinChecks:
    """Raids, new accounts, anti-nuke counts and the roles it took away."""

    def check_member_join(
        self,
        guild_id: int,
        user_id: int = 0,
        created_at: Optional[datetime] = None,
        evidence: Optional[Evidence] = None,
    ) -> Optional[Tuple[str, str, Callable[[], str]]]:
        """Check for a join raid.

        The third item is a function that makes the description: the caller calls it once the language is known.

        A wave: evidence.users receives the accounts in this wave that are too new (all of them when raid_age_days is 0), and raid mode begins. In raid mode, a joiner whose account is too new is returned on its own (evidence is unchanged).
        """
        s = self.get_settings(guild_id)
        if not s["enabled"] or not s["raid_enabled"]:
            return None

        now = datetime.now(TZ_OFFSET).timestamp()
        window = s["raid_window"]
        if 0 < self.raid_until.get(guild_id, 0) <= now:
            self.end_raid(guild_id)  # over: its accounts are ordinary members again

        self.join_log[guild_id].append(now)
        self.join_log[guild_id] = [
            t for t in self.join_log[guild_id] if now - t < window
        ]
        self.joiners[guild_id].append(
            (now, user_id, self._is_young(created_at, s, now))
        )
        if user_id and self.raid_until.get(guild_id, 0) > now:
            self._raider(guild_id, user_id)
        self.joiners[guild_id] = [
            j for j in self.joiners[guild_id] if now - j[0] < window
        ]

        count = len(self.join_log[guild_id])
        if count >= s["raid_joins"]:
            self.join_log[guild_id].clear()
            if evidence is not None:
                evidence.wave = True
                evidence.users.update(
                    u for _, u, young in self.joiners[guild_id] if u and young
                )
            for _, joined, _ in self.joiners[guild_id]:
                if joined:
                    self._raider(guild_id, joined)
            self.joiners[guild_id].clear()
            minutes = s["raid_lift_minutes"]
            self.raid_until[guild_id] = (
                now + minutes * 60 if minutes > 0 else float("inf")
            )
            return (
                DETECT_RAID,
                s["raid_action"],
                partial(tx, "protection.19", v0=(window), v1=(count)),
            )
        if (
            self.raid_until.get(guild_id, 0) > now
            and self._is_young(created_at, s, now)
            and raid_member_action(s) is not None
        ):
            return (
                DETECT_RAID,
                raid_member_action(s),
                partial(tx, "anti_spam.young_during_raid"),
            )
        return None

    @staticmethod
    def _is_young(
        created_at: Optional[datetime], s: dict[Any, Any], now: float
    ) -> bool:
        """Whether an account counts as new during a raid (always, when the limit is 0)."""
        days = s["raid_age_days"]
        if days <= 0:
            return True
        return created_at is not None and now - created_at.timestamp() < days * 86400

    def _raider(self, guild_id: int, user_id: int) -> None:
        raiders = self.raiders[guild_id]
        if len(raiders) < RAIDERS_LIMIT:
            raiders.add(user_id)

    def raid_active(self, guild_id: int) -> bool:
        return self.raid_until.get(guild_id, 0) > datetime.now(TZ_OFFSET).timestamp()

    def end_raid(self, guild_id: int) -> None:
        self.raid_until.pop(guild_id, None)
        self.raiders.pop(guild_id, None)

    def check_new_account(
        self, guild_id: int, created_at: Optional[datetime]
    ) -> Optional[Tuple[str, str, Callable[[], str]]]:
        """A joiner whose account is younger than new_account_hours hours."""
        s = self.get_settings(guild_id)
        hours = s["new_account_hours"]
        if not s["enabled"] or hours <= 0 or created_at is None:
            return None
        age = datetime.now(TZ_OFFSET).timestamp() - created_at.timestamp()
        if age >= hours * 3600:
            return None
        return (
            DETECT_NEW_ACCOUNT,
            s["new_account_action"],
            partial(
                tx,
                "anti_spam.new_account_detail",
                v0=(max(0, int(age // 3600))),
                v1=(hours),
            ),
        )

    def check_nuke(
        self, guild_id: int, actor_id: int, kind: str, target_id: Optional[int] = None
    ) -> Optional[Tuple[str, str, str]]:
        """One member made nuke_limit dangerous actions within nuke_window seconds.

        Only nuke_enabled is read (only the owner can change it), not the main switch: an administrator turning anti-raid off cannot turn anti-nuke off with it.
        """
        s = self.get_settings(guild_id)
        if not s["nuke_enabled"] or actor_id in s["nuke_trusted"]:
            return None
        now = datetime.now(TZ_OFFSET).timestamp()
        if kind in ("ban", "kick") and target_id in self.raiders.get(guild_id, ()):
            return None  # removing an account that came in with the raid
        window = s["nuke_window"]
        log = [(t, k) for t, k in self.nuke_log[guild_id][actor_id] if now - t < window]
        log.append((now, kind))
        if len(log) < s["nuke_limit"]:
            self.nuke_log[guild_id][actor_id] = log
            return None
        self.nuke_log[guild_id].pop(actor_id, None)
        counts = Counter(k for _, k in log)
        kinds = ", ".join(f"{nuke_kind_name(k)} ×{n}" for k, n in counts.most_common())
        return (
            DETECT_NUKE,
            s["nuke_action"],
            tx("anti_spam.nuke_detail", v0=(window), v1=(len(log)), v2=(kinds)),
        )

    def save_strip(self, guild_id: int, user_id: int, role_ids: List[int]) -> None:
        """Note the roles anti-nuke took (an empty role_ids removes the record)."""
        with self._settings_lock:
            try:
                raw = read_document(self.NUKE_FILE)
            except FileNotFoundError:
                raw = {}
            if not isinstance(raw, dict):
                raise TypeError("Anti-nuke records must be an object")
            guild = raw.setdefault(str(guild_id), {})
            if role_ids:
                kept = set(guild.get(str(user_id), []))
                guild[str(user_id)] = sorted(kept | set(role_ids))
            else:
                guild.pop(str(user_id), None)
                if not guild:
                    raw.pop(str(guild_id), None)
            write_document(self.NUKE_FILE, raw)

    def get_strip(self, guild_id: int, user_id: int) -> List[int]:
        try:
            raw = read_document(self.NUKE_FILE)
        except FileNotFoundError:
            return []
        if not isinstance(raw, dict):
            raise TypeError("Anti-nuke records must be an object")
        return [int(r) for r in raw.get(str(guild_id), {}).get(str(user_id), [])]
