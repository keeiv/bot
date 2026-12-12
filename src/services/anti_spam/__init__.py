"""Spam and raid protection: what counts as spam, and what is done about it.

The cog in ``src.cogs.features.anti_spam`` listens to Discord and carries out
what this package decides.
"""

from src.services.anti_spam.constants import ACTION_BAN
from src.services.anti_spam.constants import ACTION_DELETE
from src.services.anti_spam.constants import ACTION_KICK
from src.services.anti_spam.constants import ACTION_LOCKDOWN
from src.services.anti_spam.constants import ACTION_MUTE
from src.services.anti_spam.constants import ACTION_SEVERITY
from src.services.anti_spam.constants import ACTION_WARN
from src.services.anti_spam.constants import ALL_DETECTIONS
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
from src.services.anti_spam.constants import EMOJI_RE
from src.services.anti_spam.constants import INVITE_RE
from src.services.anti_spam.constants import MASKED_LINK_RE
from src.services.anti_spam.constants import NUKE_ACTIONS
from src.services.anti_spam.constants import NUKE_KINDS
from src.services.anti_spam.constants import NUKE_STRIP
from src.services.anti_spam.constants import RAIDERS_LIMIT
from src.services.anti_spam.constants import RECENT_LIMIT
from src.services.anti_spam.constants import RECENT_SECONDS
from src.services.anti_spam.constants import SIGNATURE_LIMIT
from src.services.anti_spam.constants import SIMILAR_MIN_LENGTH
from src.services.anti_spam.constants import SIMILAR_RATIO
from src.services.anti_spam.constants import TZ_OFFSET
from src.services.anti_spam.constants import URL_RE
from src.services.anti_spam.constants import VALID_ACTIONS
from src.services.anti_spam.manager import AntiSpamManager
from src.services.anti_spam.matching import Evidence
from src.services.anti_spam.matching import is_similar
from src.services.anti_spam.matching import message_signature
from src.services.anti_spam.phishing import bait_named
from src.services.anti_spam.phishing import BAIT_WORDS
from src.services.anti_spam.phishing import domain_listed
from src.services.anti_spam.phishing import imitates
from src.services.anti_spam.phishing import link_host
from src.services.anti_spam.phishing import lookalike_brand
from src.services.anti_spam.phishing import LOOSE_BRANDS
from src.services.anti_spam.phishing import LURE_TEXT_RE
from src.services.anti_spam.phishing import LURE_WORDS
from src.services.anti_spam.phishing import OFFICIAL_DOMAINS
from src.services.anti_spam.phishing import SHORTENERS
from src.services.anti_spam.phishing import STRICT_BRANDS
from src.services.anti_spam.presentation import action_name
from src.services.anti_spam.presentation import ACTION_NAMES
from src.services.anti_spam.presentation import create_anti_spam_log_embed
from src.services.anti_spam.presentation import create_nuke_alert_embed
from src.services.anti_spam.presentation import create_raid_alert_embed
from src.services.anti_spam.presentation import DETECT_COLORS
from src.services.anti_spam.presentation import DETECT_NAMES
from src.services.anti_spam.presentation import detection_name
from src.services.anti_spam.presentation import nuke_kind_name
from src.services.anti_spam.presentation import raid_member_action
from src.services.anti_spam.settings import DEFAULT_SETTINGS

__all__ = [
    "ACTION_BAN",
    "ACTION_DELETE",
    "ACTION_KICK",
    "ACTION_LOCKDOWN",
    "ACTION_MUTE",
    "ACTION_NAMES",
    "ACTION_SEVERITY",
    "ACTION_WARN",
    "ALL_DETECTIONS",
    "AntiSpamManager",
    "BAIT_WORDS",
    "DEFAULT_SETTINGS",
    "DETECT_ATTACHMENT",
    "DETECT_COLORS",
    "DETECT_COORDINATED",
    "DETECT_DUPLICATE",
    "DETECT_EMOJI",
    "DETECT_FLOOD",
    "DETECT_LINK",
    "DETECT_MENTION",
    "DETECT_NAMES",
    "DETECT_NEWLINE",
    "DETECT_NEW_ACCOUNT",
    "DETECT_NUKE",
    "DETECT_PHISHING",
    "DETECT_RAID",
    "DETECT_SIMILAR",
    "EMOJI_RE",
    "Evidence",
    "INVITE_RE",
    "LOOSE_BRANDS",
    "LURE_TEXT_RE",
    "LURE_WORDS",
    "MASKED_LINK_RE",
    "NUKE_ACTIONS",
    "NUKE_KINDS",
    "NUKE_STRIP",
    "OFFICIAL_DOMAINS",
    "RAIDERS_LIMIT",
    "RECENT_LIMIT",
    "RECENT_SECONDS",
    "SHORTENERS",
    "SIGNATURE_LIMIT",
    "SIMILAR_MIN_LENGTH",
    "SIMILAR_RATIO",
    "STRICT_BRANDS",
    "TZ_OFFSET",
    "URL_RE",
    "VALID_ACTIONS",
    "action_name",
    "bait_named",
    "create_anti_spam_log_embed",
    "create_nuke_alert_embed",
    "create_raid_alert_embed",
    "detection_name",
    "domain_listed",
    "imitates",
    "is_similar",
    "link_host",
    "lookalike_brand",
    "message_signature",
    "nuke_kind_name",
    "raid_member_action",
]
