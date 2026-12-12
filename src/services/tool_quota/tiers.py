"""The quota tiers, and the small rules about ids, points and weeks."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
import math

from src.utils.i18n import text as tx

MIB = 1024 * 1024
TAIPEI = timezone(timedelta(hours=8))
TIERS = (
    {
        "name": "Free.",
        "days": 0,
        "weekly": 60,
        "rolling": 12,
        "batch": 1,
        "max_mb": 2,
        "seconds": 4,
        "color": "#94a3b8",
    },
    {
        "name": "Run.",
        "days": 30,
        "weekly": 500,
        "rolling": 80,
        "batch": 1,
        "max_mb": 8,
        "seconds": 15,
        "color": "#38bdf8",
    },
    {
        "name": "Dash.",
        "days": 60,
        "weekly": 1500,
        "rolling": 200,
        "batch": 3,
        "max_mb": 16,
        "seconds": 30,
        "color": "#34d399",
    },
    {
        "name": "Grow.",
        "days": 120,
        "weekly": 4000,
        "rolling": 500,
        "batch": 8,
        "max_mb": 32,
        "seconds": 45,
        "color": "#a78bfa",
    },
    {
        "name": "Ultra.",
        "days": 180,
        "weekly": 10000,
        "rolling": 1200,
        "batch": 16,
        "max_mb": 64,
        "seconds": 60,
        "color": "#fbbf24",
    },
)
# Private entitlement: deliberately excluded from the public progression list.
NOVA_TIER = {
    **TIERS[-1],
    "name": "Nova 20x.",
    "days": 0,
    "weekly": TIERS[-1]["weekly"] * 20,
    "rolling": TIERS[-1]["rolling"] * 20,
    "color": "#67e8f9",
    "hidden": True,
}
RESERVATION_SECONDS = 300
# An AI hold outlives the longest request: 45 s queued, 240 s drawing, then delivery.
AI_RESERVATION_SECONDS = 900


def valid_id(value):
    value = str(value)
    if (
        not value.isascii()
        or not value.isdecimal()
        or not 1 <= len(value) <= 20
        or int(value) == 0
    ):
        raise ValueError(tx("tool_quota.invalid_discord_id"))
    return value


def job_seconds(count):
    return min(60, 15 + count * 5)


def points(size, seconds):
    return max(1, math.ceil(size / MIB + max(0, seconds) * 2))


def week_start(now):
    local = datetime.fromtimestamp(now, TAIPEI)
    return (
        (local - timedelta(days=local.weekday()))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
