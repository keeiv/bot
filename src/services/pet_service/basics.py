"""Amounts, the error and the name rule the companion service shares."""

from datetime import timedelta
from datetime import timezone
import os
import re
from typing import Any

from src.services import pet_rules as rules

ROOT = os.path.join("data", "storage", "pets")
TZ = timezone(timedelta(hours=8))
NAME_RE = re.compile(r"^[^\s@#`*_~|<>:/\\\[\]()]{1,12}$")
START_COINS = 100
START_BAG = {rules.SAND: 5}
RENAME_COINS = 100
DAILY_COINS = 50
DAILY_XP = 30
CARE_XP = 5  # keeper experience for a feed, a play session or a nap
CARE_PET_XP = 6
FEED_SATIETY, FEED_MOOD = 35, 5
PLAY_MOOD, PLAY_ENERGY = 30, 10
BOSS_ENERGY = 10
BOSS_OWNER_XP = 15
DUEL_OWNER_XP = 8


class PetError(Exception):
    """A refusal the keeper can read; ``code`` names the message."""

    # The values fill the message; this is never pickled or copied.
    def __init__(self, code: str, **values: Any) -> None:  # noqa: B042
        super().__init__(code)
        self.code = code
        self.values = values


def valid_name(name: str) -> str:
    name = name.strip()
    if not NAME_RE.match(name):
        raise PetError("bad_name")
    return name
