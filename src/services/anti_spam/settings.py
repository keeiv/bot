"""The settings a server starts with."""

from src.services.anti_spam.constants import ACTION_DELETE
from src.services.anti_spam.constants import ACTION_KICK
from src.services.anti_spam.constants import ACTION_LOCKDOWN
from src.services.anti_spam.constants import ACTION_MUTE
from src.services.anti_spam.constants import NUKE_STRIP

# Default settings
DEFAULT_SETTINGS = {
    "enabled": True,
    # Flood detection
    "flood_messages": 10,
    "flood_window": 10,
    "flood_action": ACTION_MUTE,
    # Repeated content detection
    "duplicate_enabled": True,
    "duplicate_count": 4,
    "duplicate_window": 30,
    "duplicate_action": ACTION_DELETE,
    # Mention spam detection
    "mention_enabled": True,
    "mention_limit": 8,
    "mention_action": ACTION_MUTE,
    # Link and invite detection
    "link_enabled": True,
    "link_limit": 5,
    "link_window": 15,
    "link_action": ACTION_DELETE,
    "invite_auto_delete": True,
    # Emoji spam detection
    "emoji_enabled": True,
    "emoji_limit": 20,
    "emoji_action": ACTION_DELETE,
    # Line-break spam detection
    "newline_enabled": True,
    "newline_limit": 30,
    "newline_action": ACTION_DELETE,
    # Raid detection
    "raid_enabled": True,
    "raid_joins": 10,
    "raid_window": 30,
    "raid_action": ACTION_LOCKDOWN,
    # During a raid: how long until the lockdown lifts itself (0 = by hand), and joiners whose account is younger than this many days are acted on at once
    "raid_lift_minutes": 30,
    "raid_age_days": 7,
    # Alike content across channels and accounts
    "similar_enabled": True,
    "similar_channels": 3,
    "similar_users": 4,
    "similar_window": 30,
    "similar_action": ACTION_MUTE,
    # Attachment and sticker spam
    "attachment_enabled": True,
    "attachment_limit": 8,
    "attachment_window": 15,
    "attachment_action": ACTION_DELETE,
    # Malicious links
    "phishing_enabled": True,
    "phishing_action": ACTION_MUTE,
    "allowed_domains": [],
    "blocked_domains": [],
    # New-account threshold (hours, 0 = off)
    "new_account_hours": 0,
    "new_account_action": ACTION_KICK,
    # Anti-nuke: how many dangerous actions one member made within the window
    "nuke_enabled": True,
    "nuke_limit": 5,
    "nuke_window": 30,
    "nuke_action": NUKE_STRIP,
    "nuke_trusted": [],
    # Automatic escalation
    "auto_escalate": True,
    "escalate_strikes": 3,
    "escalate_window": 600,
    # Punishment length
    "mute_duration": 3600,
    "ban_delete_days": 1,
    # Whitelist
    "whitelisted_roles": [],
    "whitelisted_channels": [],
}
