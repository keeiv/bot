"""The anti-spam manager: settings, the allow list and the detection engine."""

from collections import defaultdict
import copy
from datetime import datetime
import json
import os
import threading
from typing import Any, Dict, Iterable, List, Optional, Tuple

import discord

from src.services.anti_spam.constants import INVITE_RE
from src.services.anti_spam.constants import RECENT_SECONDS
from src.services.anti_spam.constants import TZ_OFFSET
from src.services.anti_spam.detectors import Detectors
from src.services.anti_spam.joins import JoinChecks
from src.services.anti_spam.lockdowns import LockdownStore
from src.services.anti_spam.matching import Evidence
from src.services.anti_spam.matching import message_signature
from src.services.anti_spam.settings import DEFAULT_SETTINGS
from src.utils.document_store import open_document
from src.utils.document_store import read_document


class AntiSpamManager(Detectors, JoinChecks, LockdownStore):
    """Anti-raid manager: layered detection and automatic escalation.

    The detectors, the join checks and the lockdown store are parts of this
    one object: they share its records and settings through ``self``.
    """

    SETTINGS_FILE = "data/storage/anti_spam_settings.json"
    # Lockdowns in force, with each channel's send_messages before it, so a
    # restart can still lift them, and whether every channel was locked yet:
    # {guild_id: {"channels": {channel_id: True | False | None}, "complete": bool}}
    LOCKDOWN_FILE = "data/storage/anti_spam_lockdowns.json"
    # Roles taken from someone stopped by anti-nuke, for nuke_restore:
    # {guild_id: {user_id: [role_id]}}
    NUKE_FILE = "data/storage/anti_nuke_strips.json"

    def __init__(self) -> None:
        # {guild_id: settings}
        self._settings_lock = threading.RLock()
        self._settings: Dict[int, dict[Any, Any]] = self._load_all_settings()
        # {guild_id: {user_id: [timestamp]}}: message timestamps
        self.message_log: Dict[int, Dict[int, List[float]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # {guild_id: {user_id: [content]}}: recent content (duplicate detection)
        self.content_log: Dict[int, Dict[int, List[Tuple[float, str]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # {guild_id: {user_id: [timestamp]}}: link timestamps
        self.link_log: Dict[int, Dict[int, List[float]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # {guild_id: [timestamp]}: join timestamps (raid detection)
        self.join_log: Dict[int, List[float]] = defaultdict(list)
        # {guild_id: {user_id: [(timestamp, detection_type)]}}: violation records
        self.strike_log: Dict[int, Dict[int, List[Tuple[float, str]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # {guild_id: bool}: whether a lockdown is on
        self.lockdown_active: Dict[int, bool] = {}
        # {guild_id: timestamp}: when the lockdown lifts itself
        self.lockdown_until: Dict[int, float] = {}
        # {guild_id: timestamp}: when raid mode ends (new accounts joining meanwhile are acted on at once)
        self.raid_until: Dict[int, float] = {}
        # {guild_id: [(timestamp, user_id, account_is_new)]}: used to find the wave of accounts in a raid
        self.joiners: Dict[int, List[Tuple[float, int, bool]]] = defaultdict(list)
        # {guild_id: {user_id: [(timestamp, channel_id, message_id, signature)]}}
        self.recent_messages: Dict[
            int, Dict[int, List[Tuple[float, int, int, str]]]
        ] = defaultdict(lambda: defaultdict(list))
        # {guild_id: [(timestamp, user_id, channel_id, message_id, signature)]}
        self.guild_messages: Dict[int, List[Tuple[float, int, int, int, str]]] = (
            defaultdict(list)
        )
        # {guild_id: [(until, signature)]}: content confirmed as multi-account spam
        self.hot_signatures: Dict[int, List[Tuple[float, str]]] = defaultdict(list)
        # {guild_id: {user_id: [timestamp]}}: attachment and sticker timestamps
        self.attachment_log: Dict[int, Dict[int, List[float]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # {guild_id: {user_id}}: accounts that joined during a raid (banning or kicking them is not damage)
        self.raiders: Dict[int, set[int]] = defaultdict(set)
        # {guild_id: {user_id: [(timestamp, kind)]}}: dangerous actions
        self.nuke_log: Dict[int, Dict[int, List[Tuple[float, str]]]] = defaultdict(
            lambda: defaultdict(list)
        )

    # ── Settings management ───────────────────────────────────────────

    def _load_all_settings(self) -> Dict[int, dict[Any, Any]]:
        try:
            raw = read_document(self.SETTINGS_FILE)
        except FileNotFoundError:
            return {}
        if not isinstance(raw, dict):
            raise TypeError("Anti-spam configuration must be an object")
        return {int(k): v for k, v in raw.items()}

    def _save_all_settings(self, settings=None) -> None:
        proposed = self._settings if settings is None else settings
        os.makedirs(os.path.dirname(self.SETTINGS_FILE), exist_ok=True)
        with open_document(self.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {str(k): v for k, v in proposed.items()},
                f,
                ensure_ascii=False,
                indent=2,
            )

    @property
    def settings(self):
        with self._settings_lock:
            return copy.deepcopy(self._settings)

    def get_settings(self, guild_id: int) -> dict[Any, Any]:
        """Return a detached snapshot; settings added since a guild saved get their defaults."""
        return copy.deepcopy({**DEFAULT_SETTINGS, **self._settings.get(guild_id, {})})

    def _view(self, guild_id: int) -> dict[Any, Any]:
        """The same settings without the copy, for code that only reads them.

        Every message is checked against these, so the copy is worth saving.
        Nothing may change the result or the lists inside it.
        """
        return {**DEFAULT_SETTINGS, **self._settings.get(guild_id, {})}

    def update_settings(self, guild_id: int, updates: dict[Any, Any]) -> None:
        with self._settings_lock:
            proposed = copy.deepcopy(self._settings)
            proposed[guild_id] = {
                **copy.deepcopy(DEFAULT_SETTINGS),
                **proposed.get(guild_id, {}),
                **copy.deepcopy(updates),
            }
            self._save_all_settings(proposed)
            self._settings = proposed

    def update_whitelist(self, guild_id, action, role_id=None, channel_id=None):
        """Return changed kinds only after successfully persisting the lists."""
        if action not in ("add", "remove"):
            raise ValueError("Invalid whitelist action")
        with self._settings_lock:
            settings = self.get_settings(guild_id)
            changes = []
            for kind, item in (("roles", role_id), ("channels", channel_id)):
                if item is None:
                    continue
                items = settings["whitelisted_" + kind]
                if action == "add" and item not in items:
                    items.append(item)
                    changes.append(kind)
                elif action == "remove" and item in items:
                    items.remove(item)
                    changes.append(kind)
            if changes:
                self.update_settings(guild_id, settings)
            return changes

    def update_list(self, guild_id: int, key: str, action: str, item: Any) -> bool:
        """Add to or remove from a list setting; whether it changed (saved first)."""
        if action not in ("add", "remove") or not isinstance(
            DEFAULT_SETTINGS.get(key), list
        ):
            raise ValueError("Invalid list update")
        with self._settings_lock:
            items = self.get_settings(guild_id)[key]
            if (item in items) == (action == "add"):
                return False
            if action == "add":
                items.append(item)
            else:
                items.remove(item)
            self.update_settings(guild_id, {key: items})
            return True

    def is_whitelisted(
        self, guild_id: int, member: discord.Member, channel_id: int
    ) -> bool:
        """Check whether the member or channel is whitelisted."""
        s = self._view(guild_id)
        if channel_id in s["whitelisted_channels"]:
            return True
        member_role_ids = {r.id for r in member.roles}
        if member_role_ids & set(s["whitelisted_roles"]):
            return True
        return False

    # ── Core detection engine ─────────────────────────────────────────

    def check_message(
        self,
        guild_id: int,
        user_id: int,
        content: str,
        channel_id: int,
        member: Optional[discord.Member] = None,
        *,
        message_id: int = 0,
        attachments: Iterable[str] = (),
        stickers: Iterable[str] = (),
        evidence: Optional[Evidence] = None,
    ) -> List[Tuple[str, str, str]]:
        """Check a message fully; return the list of triggers.

        attachments holds each attachment's "name:size"; stickers holds sticker IDs.
        On a trigger, evidence receives this member's recent messages in every channel, and the other accounts spamming along.

        Returns: [(detection_type, action, detail_text), ...]
        """
        s = self._view(guild_id)
        if not s["enabled"]:
            return []

        # Skipped by the whitelist
        if member and self.is_whitelisted(guild_id, member, channel_id):
            return []

        now = datetime.now(TZ_OFFSET).timestamp()
        attachments, stickers = list(attachments), list(stickers)
        signature = message_signature(content, attachments, stickers)
        evidence = evidence if evidence is not None else Evidence()
        triggers = []

        # 0) Malicious links
        if s["phishing_enabled"] and content:
            phishing = self._check_phishing(content, s)
            if phishing:
                triggers.append(phishing)

        recent = self._remember(
            guild_id, user_id, now, channel_id, message_id, signature
        )

        # Alike content across channels and accounts
        if s["similar_enabled"] and signature:
            similar = self._check_similar(
                guild_id,
                user_id,
                now,
                channel_id,
                message_id,
                signature,
                message_signature(content),
                recent,
                s,
                evidence,
            )
            if similar:
                triggers.append(similar)

        # Attachment and sticker spam
        if s["attachment_enabled"] and (attachments or stickers):
            attached = self._check_attachments(
                guild_id, user_id, now, len(attachments) + len(stickers), s
            )
            if attached:
                triggers.append(attached)

        # 1) Message flood detection
        flood = self._check_flood(guild_id, user_id, now, s)
        if flood:
            triggers.append(flood)

        # 2) Repeated content detection
        if s["duplicate_enabled"] and content:
            dup = self._check_duplicate(guild_id, user_id, now, content, s)
            if dup:
                triggers.append(dup)

        # 3) Mention spam detection
        if s["mention_enabled"] and content:
            mention = self._check_mentions(content, s)
            if mention:
                triggers.append(mention)

        # 4) Link and invite spam detection
        if s["link_enabled"] and content:
            link = self._check_links(guild_id, user_id, now, content, s)
            if link:
                triggers.append(link)

        # 5) Emoji spam detection
        if s["emoji_enabled"] and content:
            emoji = self._check_emoji(content, s)
            if emoji:
                triggers.append(emoji)

        # 6) Line-break spam detection
        if s["newline_enabled"] and content:
            newline = self._check_newline(content, s)
            if newline:
                triggers.append(newline)

        # This member's recent messages in every channel must be clearable together
        if triggers:
            evidence.messages.update(
                (ch, msg)
                for at, ch, msg, _ in recent
                if msg and now - at < RECENT_SECONDS
            )

        # Record the violation and escalate automatically
        if triggers and s["auto_escalate"]:
            triggers = self._apply_escalation(guild_id, user_id, now, triggers, s)

        return triggers

    def prune(self, now: Optional[float] = None) -> None:
        """Drop detection records that expired, so the dictionaries do not only grow over a long run."""
        now = now if now is not None else datetime.now(TZ_OFFSET).timestamp()
        horizon = 3600

        def last(entries: list) -> float:
            if not entries:
                return 0.0
            item = entries[-1]
            return item[0] if isinstance(item, tuple) else item

        for log, keep in (
            (self.message_log, horizon),
            (self.content_log, horizon),
            (self.link_log, horizon),
            (self.strike_log, 86400),  # escalate_window can be long
            (self.recent_messages, horizon),
            (self.attachment_log, horizon),
            (self.nuke_log, horizon),
        ):
            for guild_id in list(log):
                users = log[guild_id]
                for user_id in [
                    u for u, entries in users.items() if now - last(entries) > keep
                ]:
                    del users[user_id]
                if not users:
                    del log[guild_id]
        for flat in (self.join_log, self.joiners, self.guild_messages):
            for guild_id in [
                g for g, entries in flat.items() if now - last(entries) > horizon
            ]:
                del flat[guild_id]
        for guild_id in list(self.hot_signatures):
            self.hot_signatures[guild_id] = [
                (until, sig)
                for until, sig in self.hot_signatures[guild_id]
                if until > now
            ]
            if not self.hot_signatures[guild_id]:
                del self.hot_signatures[guild_id]
        for guild_id in [g for g, until in self.raid_until.items() if until <= now]:
            self.end_raid(guild_id)

    def is_invite_link(self, content: str, guild_id: int) -> bool:
        """Quick check for an invite link."""
        s = self._view(guild_id)
        return bool(s["invite_auto_delete"] and INVITE_RE.search(content))

    def reset_user(self, guild_id: int, user_id: int) -> None:
        """Reset every record of a user."""
        for log in (
            self.message_log,
            self.content_log,
            self.link_log,
            self.recent_messages,
            self.attachment_log,
        ):
            if guild_id in log and user_id in log[guild_id]:
                log[guild_id][user_id] = []

    def get_user_strikes(self, guild_id: int, user_id: int) -> int:
        """How many violations a user has now."""
        s = self.get_settings(guild_id)
        now = datetime.now(TZ_OFFSET).timestamp()
        window = s["escalate_window"]
        strikes = self.strike_log[guild_id][user_id]
        return len([t for t, _ in strikes if now - t < window])
