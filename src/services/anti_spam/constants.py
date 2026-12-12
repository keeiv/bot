"""Detection and action names, patterns and limits of spam protection."""

from datetime import timedelta
from datetime import timezone
import re

# The UTC+8 time zone
TZ_OFFSET = timezone(timedelta(hours=8))

# ── Detection type constants ──────────────────────────────────────
DETECT_FLOOD = "flood"  # Message flood
DETECT_DUPLICATE = "duplicate"  # Repeated content
DETECT_MENTION = "mention"  # Mention spam
DETECT_LINK = "link"  # Link and invite spam
DETECT_EMOJI = "emoji"  # Emoji spam
DETECT_NEWLINE = "newline"  # Line-break spam
DETECT_RAID = "raid"  # Join raid
DETECT_SIMILAR = "similar"  # One member posting alike content across channels
DETECT_COORDINATED = "coordinated"  # Several accounts posting alike content
DETECT_ATTACHMENT = "attachment"  # Attachment and sticker spam
DETECT_PHISHING = "phishing"  # Malicious links
DETECT_NEW_ACCOUNT = "new_account"  # A new account joined
DETECT_NUKE = "nuke"  # Mass deletion of channels or roles, mass bans

ALL_DETECTIONS = [
    DETECT_FLOOD,
    DETECT_DUPLICATE,
    DETECT_MENTION,
    DETECT_LINK,
    DETECT_EMOJI,
    DETECT_NEWLINE,
    DETECT_RAID,
    DETECT_SIMILAR,
    DETECT_COORDINATED,
    DETECT_ATTACHMENT,
    DETECT_PHISHING,
    DETECT_NEW_ACCOUNT,
    DETECT_NUKE,
]

# ── Action constants (least severe first) ─────────────────────────
ACTION_WARN = "warn"
ACTION_DELETE = "delete"
ACTION_MUTE = "mute"
ACTION_KICK = "kick"
ACTION_BAN = "ban"
ACTION_LOCKDOWN = "lockdown"

ACTION_SEVERITY = {
    ACTION_WARN: 0,
    ACTION_DELETE: 1,
    ACTION_MUTE: 2,
    ACTION_KICK: 3,
    ACTION_BAN: 4,
    ACTION_LOCKDOWN: 5,
}

VALID_ACTIONS = list(ACTION_SEVERITY.keys())

# Anti-nuke actions: take the roles (nuke_restore gives them back), kick or ban
NUKE_STRIP = "strip"
NUKE_ACTIONS = [NUKE_STRIP, ACTION_KICK, ACTION_BAN]
# Actions that count toward anti-nuke (audit log)
NUKE_KINDS = [
    "channel_delete",
    "channel_create",
    "role_delete",
    "ban",
    "kick",
    "prune",
    "webhook_create",
]

# Regular expressions
INVITE_RE = re.compile(
    r"(discord\.gg|discord\.com/invite|discordapp\.com/invite)/[A-Za-z0-9\-]+",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
EMOJI_RE = re.compile(r"<a?:\w+:\d+>|[\U0001F600-\U0001FAFF]")
# [text that looks like a URL](the real URL)
MASKED_LINK_RE = re.compile(r"\[([^\]\n]{1,200})\]\(\s*<?(https?://[^)\s>]+)>?\s*\)")

# ── Alike content ─────────────────────────────────────────────────
_INVISIBLE_RE = re.compile("[\u00ad\u200b-\u200f\u2060-\u2064\ufeff]")
_SPACE_RE = re.compile(r"\s+")
_RUN_RE = re.compile(r"(.)\1{3,}")
SIMILAR_RATIO = 0.85
# Shorter texts only count when identical: "hi" and "ok" are not alike.
SIMILAR_MIN_LENGTH = 10
SIGNATURE_LIMIT = 300
# How long a member's messages are kept so a detection can remove them everywhere.
RECENT_SECONDS = 60
RECENT_LIMIT = 50
RAIDERS_LIMIT = 5000  # accounts of one raid remembered per server
