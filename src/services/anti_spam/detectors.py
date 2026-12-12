"""The checks one message goes through, and how repeat offences escalate."""

from typing import Any, List, Optional, Tuple

from src.services.anti_spam.constants import ACTION_LOCKDOWN
from src.services.anti_spam.constants import ACTION_SEVERITY
from src.services.anti_spam.constants import DETECT_ATTACHMENT
from src.services.anti_spam.constants import DETECT_COORDINATED
from src.services.anti_spam.constants import DETECT_DUPLICATE
from src.services.anti_spam.constants import DETECT_EMOJI
from src.services.anti_spam.constants import DETECT_FLOOD
from src.services.anti_spam.constants import DETECT_LINK
from src.services.anti_spam.constants import DETECT_MENTION
from src.services.anti_spam.constants import DETECT_NEWLINE
from src.services.anti_spam.constants import DETECT_PHISHING
from src.services.anti_spam.constants import DETECT_SIMILAR
from src.services.anti_spam.constants import EMOJI_RE
from src.services.anti_spam.constants import INVITE_RE
from src.services.anti_spam.constants import MASKED_LINK_RE
from src.services.anti_spam.constants import RECENT_LIMIT
from src.services.anti_spam.constants import RECENT_SECONDS
from src.services.anti_spam.constants import URL_RE
from src.services.anti_spam.matching import Evidence
from src.services.anti_spam.matching import is_similar
from src.services.anti_spam.matching import message_signature
from src.services.anti_spam.phishing import bait_named
from src.services.anti_spam.phishing import domain_listed
from src.services.anti_spam.phishing import imitates
from src.services.anti_spam.phishing import link_host
from src.services.anti_spam.phishing import lookalike_brand
from src.services.anti_spam.phishing import LURE_TEXT_RE
from src.services.anti_spam.phishing import OFFICIAL_DOMAINS
from src.services.anti_spam.phishing import SHORTENERS
from src.utils.i18n import text as tx


class Detectors:
    """One method for each kind of spam, sharing the manager's records."""

    # ── Detection submodules ──────────────────────────────────────────

    def _check_flood(
        self, guild_id: int, user_id: int, now: float, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Flood detection."""
        window = s["flood_window"]
        limit = s["flood_messages"]

        log = self.message_log[guild_id][user_id]
        log.append(now)
        # Drop expired entries
        self.message_log[guild_id][user_id] = [t for t in log if now - t < window]

        count = len(self.message_log[guild_id][user_id])
        if count > limit:
            return (
                DETECT_FLOOD,
                s["flood_action"],
                tx("protection.20", v0=(window), v1=(count), v2=(limit)),
            )
        return None

    def _check_duplicate(
        self, guild_id: int, user_id: int, now: float, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Repeated content detection."""
        window = s["duplicate_window"]
        limit = s["duplicate_count"]

        log = self.content_log[guild_id][user_id]
        normalized = message_signature(content)
        log.append((now, normalized))

        # Drop expired entries
        self.content_log[guild_id][user_id] = [
            (t, c) for t, c in log if now - t < window
        ]

        # Count how often the same or nearly the same content appears
        dup_count = sum(
            1
            for _, c in self.content_log[guild_id][user_id]
            if is_similar(c, normalized)
        )

        if dup_count >= limit:
            return (
                DETECT_DUPLICATE,
                s["duplicate_action"],
                tx("protection.21", v0=(window), v1=(dup_count)),
            )
        return None

    def _check_mentions(
        self, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Mention spam detection."""
        limit = s["mention_limit"]
        mention_count = (
            content.count("<@") + content.count("@everyone") + content.count("@here")
        )

        if mention_count >= limit:
            return (
                DETECT_MENTION,
                s["mention_action"],
                tx("protection.22", v0=(mention_count)),
            )
        return None

    def _check_links(
        self, guild_id: int, user_id: int, now: float, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Link spam detection."""
        urls = URL_RE.findall(content)
        if not urls:
            return None

        window = s["link_window"]
        limit = s["link_limit"]

        log = self.link_log[guild_id][user_id]
        for _ in urls:
            log.append(now)

        self.link_log[guild_id][user_id] = [t for t in log if now - t < window]

        count = len(self.link_log[guild_id][user_id])
        if count >= limit:
            has_invite = bool(INVITE_RE.search(content))
            detail = tx("protection.9", v0=(window), v1=(count))
            if has_invite:
                detail += tx("protection.23")
            return (DETECT_LINK, s["link_action"], detail)
        return None

    def _check_emoji(
        self, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Emoji spam detection."""
        limit = s["emoji_limit"]
        count = len(EMOJI_RE.findall(content))

        if count >= limit:
            return (
                DETECT_EMOJI,
                s["emoji_action"],
                tx("protection.24", v0=(count)),
            )
        return None

    def _check_newline(
        self, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Line-break spam detection."""
        limit = s["newline_limit"]
        count = content.count("\n")

        if count >= limit:
            return (
                DETECT_NEWLINE,
                s["newline_action"],
                tx("protection.25", v0=(count)),
            )
        return None

    def _remember(
        self,
        guild_id: int,
        user_id: int,
        now: float,
        channel_id: int,
        message_id: int,
        signature: str,
    ) -> List[Tuple[float, int, int, str]]:
        """Note this message; return this member's recent messages (this one included)."""
        keep = max(RECENT_SECONDS, self.get_settings(guild_id)["similar_window"])
        recent = [
            m for m in self.recent_messages[guild_id][user_id] if now - m[0] < keep
        ]
        recent.append((now, channel_id, message_id, signature))
        recent = recent[-RECENT_LIMIT:]
        self.recent_messages[guild_id][user_id] = recent
        return recent

    def _check_similar(
        self,
        guild_id: int,
        user_id: int,
        now: float,
        channel_id: int,
        message_id: int,
        signature: str,
        text: str,
        recent: List[Tuple[float, int, int, str]],
        s: dict[Any, Any],
        evidence: Evidence,
    ) -> Optional[Tuple[str, str, str]]:
        """One member posting alike content across channels, or several accounts posting alike content."""
        window = s["similar_window"]
        action = s["similar_action"]

        # One member: how many different channels the alike content appears in
        if len(signature) >= 5 or "[file:" in signature or "[sticker:" in signature:
            alike = [
                m for m in recent if now - m[0] < window and is_similar(m[3], signature)
            ]
            channels = {m[1] for m in alike}
            if len(channels) >= s["similar_channels"]:
                evidence.messages.update((m[1], m[2]) for m in alike if m[2])
                return (
                    DETECT_SIMILAR,
                    action,
                    tx("anti_spam.similar_detail", v0=(window), v1=(len(channels))),
                )

        # Several accounts are compared by text only: short phrases (good morning, haha) do not count; the same file name and size do not mean the same file
        signature = text
        if not (len(signature) >= 20 or URL_RE.search(signature)):
            return None
        hot = [
            (until, sig) for until, sig in self.hot_signatures[guild_id] if until > now
        ]
        self.hot_signatures[guild_id] = hot
        log = [m for m in self.guild_messages[guild_id] if now - m[0] < window]
        log.append((now, user_id, channel_id, message_id, signature))
        self.guild_messages[guild_id] = log[-200:]
        if any(is_similar(sig, signature) for _, sig in hot):
            # a wave already caught: whoever joins in now is part of it
            return (DETECT_COORDINATED, action, tx("anti_spam.coordinated_more"))
        alike = [m for m in log if is_similar(m[4], signature)]
        users = {m[1] for m in alike}
        if len(users) < s["similar_users"]:
            return None
        # Whoever said it first may be the one being copied, so alts repeating someone
        # cannot get that person punished. Their words stay up too, but a link goes:
        # that is what a wave spreads, and losing one message is all a set-up can cost.
        first = min(alike, key=lambda m: m[0])[1]
        keep_first = not URL_RE.search(signature)
        evidence.users.update(users - {user_id, first})
        evidence.messages.update(
            (m[2], m[3]) for m in alike if m[3] and not (keep_first and m[1] == first)
        )
        self.hot_signatures[guild_id].append((now + window, signature))
        self.guild_messages[guild_id] = [m for m in log if m not in alike]
        return (
            DETECT_COORDINATED,
            action,
            tx("anti_spam.coordinated_detail", v0=(window), v1=(len(users))),
        )

    def _check_attachments(
        self, guild_id: int, user_id: int, now: float, count: int, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Attachment and sticker spam."""
        window = s["attachment_window"]
        log = [t for t in self.attachment_log[guild_id][user_id] if now - t < window]
        log.extend([now] * count)
        self.attachment_log[guild_id][user_id] = log
        if len(log) >= s["attachment_limit"]:
            return (
                DETECT_ATTACHMENT,
                s["attachment_action"],
                tx("anti_spam.attachment_detail", v0=(window), v1=(len(log))),
            )
        return None

    def _check_phishing(
        self, content: str, s: dict[Any, Any]
    ) -> Optional[Tuple[str, str, str]]:
        """Malicious links: block list, look-alike domains, disguised links, free Nitro bait."""
        allowed = [d.casefold() for d in s["allowed_domains"]]
        blocked = [d.casefold() for d in s["blocked_domains"]]
        urls = URL_RE.findall(content)
        hosts = [link_host(url) for url in urls]
        for host in hosts:
            if not host or domain_listed(host, allowed):
                continue
            if domain_listed(host, blocked):
                return self._phishing(s, tx("anti_spam.phishing_blocked", v0=(host)))
            brand = lookalike_brand(host)
            if brand:
                return self._phishing(
                    s, tx("anti_spam.phishing_lookalike", v0=(host), v1=(brand))
                )
        for label, url in MASKED_LINK_RE.findall(content):
            # Only a label showing a Discord or Steam address counts: [README.md](...)
            # and [socket.io](github) are honest names, not a disguise.
            shown = link_host(label if "://" in label else "https://" + label.strip())
            target = link_host(url)
            if (
                " " not in label.strip()
                and target
                and imitates(shown)
                and not domain_listed(target, [*allowed, *OFFICIAL_DOMAINS])
            ):
                return self._phishing(
                    s, tx("anti_spam.phishing_masked", v0=(shown), v1=(target))
                )
        if LURE_TEXT_RE.search(content):
            # bait text alone also appears in warnings about the scam; it counts
            # with a hidden address (a shortener) or a host named after the bait
            for host in hosts:
                if (
                    host
                    and not domain_listed(host, [*allowed, *OFFICIAL_DOMAINS])
                    and (domain_listed(host, SHORTENERS) or bait_named(host))
                ):
                    return self._phishing(s, tx("anti_spam.phishing_lure", v0=(host)))
        return None

    @staticmethod
    def _phishing(s: dict[Any, Any], detail: str) -> Tuple[str, str, str]:
        return (DETECT_PHISHING, s["phishing_action"], detail)

    # ── Automatic escalation ──────────────────────────────────────────

    def _apply_escalation(
        self,
        guild_id: int,
        user_id: int,
        now: float,
        triggers: List[Tuple[str, str, str]],
        s: dict[Any, Any],
    ) -> List[Tuple[str, str, str]]:
        """Escalate the punishment from the violation records."""
        window = s["escalate_window"]
        threshold = s["escalate_strikes"]

        # Record this violation
        for det_type, _, _ in triggers:
            self.strike_log[guild_id][user_id].append((now, det_type))

        # Drop expired violations
        self.strike_log[guild_id][user_id] = [
            (t, d) for t, d in self.strike_log[guild_id][user_id] if now - t < window
        ]

        strike_count = len(self.strike_log[guild_id][user_id])
        if strike_count < threshold:
            return triggers

        # The escalation threshold is reached: take the most severe current action one step up
        max_severity = max(ACTION_SEVERITY.get(action, 0) for _, action, _ in triggers)

        escalated_action = None
        for act, sev in sorted(ACTION_SEVERITY.items(), key=lambda x: x[1]):
            if sev > max_severity:
                escalated_action = act
                break

        if escalated_action and escalated_action != ACTION_LOCKDOWN:
            return [
                (det, escalated_action, detail + tx("protection.27", v0=(strike_count)))
                for det, _, detail in triggers
            ]

        return triggers
