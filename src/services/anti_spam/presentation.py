"""Names of detections and actions, and the embeds that report them."""

from datetime import datetime
from typing import Any, Optional

import discord

from src.services.anti_spam.constants import ACTION_BAN
from src.services.anti_spam.constants import ACTION_DELETE
from src.services.anti_spam.constants import ACTION_KICK
from src.services.anti_spam.constants import ACTION_LOCKDOWN
from src.services.anti_spam.constants import ACTION_MUTE
from src.services.anti_spam.constants import ACTION_WARN
from src.services.anti_spam.constants import DETECT_ATTACHMENT
from src.services.anti_spam.constants import DETECT_COORDINATED
from src.services.anti_spam.constants import DETECT_DUPLICATE
from src.services.anti_spam.constants import DETECT_EMOJI
from src.services.anti_spam.constants import DETECT_FLOOD
from src.services.anti_spam.constants import DETECT_LINK
from src.services.anti_spam.constants import DETECT_MENTION
from src.services.anti_spam.constants import DETECT_NEW_ACCOUNT
from src.services.anti_spam.constants import DETECT_NEWLINE
from src.services.anti_spam.constants import DETECT_NUKE
from src.services.anti_spam.constants import DETECT_PHISHING
from src.services.anti_spam.constants import DETECT_RAID
from src.services.anti_spam.constants import DETECT_SIMILAR
from src.services.anti_spam.constants import NUKE_KINDS
from src.services.anti_spam.constants import NUKE_STRIP
from src.services.anti_spam.constants import TZ_OFFSET
from src.utils.i18n import text as tx

# ── Log embed building ────────────────────────────────────────────

DETECT_NAMES = {
    DETECT_FLOOD: "訊息洪水",
    DETECT_DUPLICATE: "重複內容",
    DETECT_MENTION: "提及轟炸",
    DETECT_LINK: "連結轟炸",
    DETECT_EMOJI: "表情轟炸",
    DETECT_NEWLINE: "換行轟炸",
    DETECT_RAID: "加入突襲",
}

ACTION_NAMES = {
    ACTION_WARN: "警告",
    ACTION_DELETE: "刪除訊息",
    ACTION_MUTE: "禁言",
    ACTION_KICK: "踢出",
    ACTION_BAN: "封禁",
    ACTION_LOCKDOWN: "封鎖頻道",
}


def detection_name(value: str, default=None) -> str:
    keys = {
        DETECT_FLOOD: "anti_spam.message_flood",
        DETECT_DUPLICATE: "protection.0",
        DETECT_MENTION: "protection.1",
        DETECT_LINK: "protection.2",
        DETECT_EMOJI: "protection.3",
        DETECT_NEWLINE: "protection.4",
        DETECT_RAID: "protection.5",
        DETECT_SIMILAR: "anti_spam.detect_similar",
        DETECT_COORDINATED: "anti_spam.detect_coordinated",
        DETECT_ATTACHMENT: "anti_spam.detect_attachment",
        DETECT_PHISHING: "anti_spam.detect_phishing",
        DETECT_NEW_ACCOUNT: "anti_spam.detect_new_account",
        DETECT_NUKE: "anti_spam.detect_nuke",
    }
    key = keys.get(value)
    return tx(key) if key else (default or value)


def nuke_kind_name(kind: str) -> str:
    return tx(f"anti_spam.nuke_kind_{kind}") if kind in NUKE_KINDS else kind


def raid_member_action(s: dict[Any, Any]) -> Optional[str]:
    """What happens to a new account in a raid.

    The raid action, a kick for a lockdown, nothing for "delete" (a joining
    account has no messages yet).
    """
    action = s["raid_action"]
    if action == ACTION_LOCKDOWN:
        return ACTION_KICK
    return (
        action
        if action in (ACTION_WARN, ACTION_MUTE, ACTION_KICK, ACTION_BAN)
        else None
    )


def action_name(value: str, default=None) -> str:
    keys = {
        ACTION_WARN: "report.warn",
        ACTION_DELETE: "protection.6",
        ACTION_MUTE: "report.mute",
        ACTION_KICK: "protection.7",
        ACTION_BAN: "report.ban",
        ACTION_LOCKDOWN: "protection.8",
        NUKE_STRIP: "anti_spam.nuke_strip",
    }
    key = keys.get(value)
    return tx(key) if key else (default or value)


DETECT_COLORS = {
    DETECT_FLOOD: discord.Color.from_rgb(255, 165, 0),
    DETECT_DUPLICATE: discord.Color.from_rgb(255, 200, 0),
    DETECT_MENTION: discord.Color.from_rgb(255, 80, 80),
    DETECT_LINK: discord.Color.from_rgb(200, 100, 200),
    DETECT_EMOJI: discord.Color.from_rgb(100, 200, 255),
    DETECT_NEWLINE: discord.Color.from_rgb(150, 150, 150),
    DETECT_RAID: discord.Color.from_rgb(255, 0, 0),
    DETECT_SIMILAR: discord.Color.from_rgb(255, 140, 60),
    DETECT_COORDINATED: discord.Color.from_rgb(230, 60, 60),
    DETECT_ATTACHMENT: discord.Color.from_rgb(120, 170, 255),
    DETECT_PHISHING: discord.Color.from_rgb(180, 0, 90),
    DETECT_NEW_ACCOUNT: discord.Color.from_rgb(255, 120, 0),
    DETECT_NUKE: discord.Color.from_rgb(150, 0, 0),
}


def create_anti_spam_log_embed(
    user_id: int,
    user_name: str,
    guild_id: int,
    guild_name: str,
    channel_id: Optional[int],
    detection_type: str,
    action: str,
    detail: str,
    strike_count: int = 0,
) -> discord.Embed:
    """Build the anti-raid log embed."""
    color = DETECT_COLORS.get(detection_type, discord.Color.from_rgb(255, 165, 0))
    type_name = detection_name(detection_type, detection_type)
    action_label = action_name(action, action)

    embed = discord.Embed(
        title=tx("protection.10", v0=(type_name)),
        color=color,
        timestamp=datetime.now(TZ_OFFSET),
    )

    embed.add_field(
        name=tx("audit_log.user"), value=f"<@{user_id}> ({user_id})", inline=False
    )
    embed.add_field(name=tx("protection.11"), value=user_name, inline=True)
    if channel_id:
        embed.add_field(
            name=tx("audit_log.channel"),
            value=f"<#{channel_id}> ({channel_id})",
            inline=True,
        )
    embed.add_field(name=tx("protection.12"), value=type_name, inline=True)
    embed.add_field(name=tx("protection.13"), value=detail, inline=False)
    embed.add_field(name=tx("protection.14"), value=action_label, inline=True)

    if strike_count > 0:
        embed.add_field(
            name=tx("protection.26"),
            value=tx("anti_spam.times", v0=(strike_count)),
            inline=True,
        )

    embed.set_footer(text=f"{guild_name} ({guild_id})")

    return embed


def create_raid_alert_embed(
    guild_name: str,
    guild_id: int,
    join_count: int,
    window: int,
    action: str,
) -> discord.Embed:
    """Build the raid alert embed."""
    action_label = action_name(action, action)

    embed = discord.Embed(
        title=tx("protection.15"),
        description=(tx("protection.16", v0=(window), v1=(join_count))),
        color=discord.Color.from_rgb(255, 0, 0),
        timestamp=datetime.now(TZ_OFFSET),
    )

    embed.add_field(name=tx("protection.14"), value=action_label, inline=True)
    embed.add_field(
        name=tx("protection.17"),
        value=(tx("protection.18")),
        inline=False,
    )
    embed.set_footer(text=f"{guild_name} ({guild_id})")

    return embed


def create_nuke_alert_embed(
    guild_name: str,
    guild_id: int,
    actor_id: int,
    detail: str,
    outcome: str,
) -> discord.Embed:
    """Build the anti-nuke alert embed."""
    embed = discord.Embed(
        title=tx("anti_spam.nuke_alert_title"),
        description=detail,
        color=DETECT_COLORS[DETECT_NUKE],
        timestamp=datetime.now(TZ_OFFSET),
    )
    embed.add_field(
        name=tx("anti_spam.nuke_actor"),
        value=f"<@{actor_id}> ({actor_id})",
        inline=False,
    )
    embed.add_field(name=tx("protection.14"), value=outcome, inline=False)
    embed.add_field(
        name=tx("protection.17"), value=tx("anti_spam.nuke_next_steps"), inline=False
    )
    embed.set_footer(text=f"{guild_name} ({guild_id})")
    return embed
