"""What an Endfield profile, operator and account are made of."""

from dataclasses import dataclass
from dataclasses import field
from typing import Optional


class EndfieldError(Exception):
    """Why a profile could not be read: ``code`` is one of the keys below."""

    # bad_uid, not_found, maintenance, rate_limited, unavailable,
    # bad_token, no_role, no_key
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Weapon:
    name: str
    rarity: int
    level: int
    potential: int


@dataclass
class Operator:
    name: str
    rarity: int
    element: str
    profession: str
    weapon_type: str
    level: int
    potential: int
    weapon: Optional[Weapon]
    sets: list[tuple[str, int]] = field(default_factory=list)  # (set, pieces)
    skills: list[tuple[str, int]] = field(default_factory=list)  # (kind, level)


@dataclass
class Profile:
    uid: str
    name: str
    region: str
    signature: str
    adventure_level: int
    world_level: int
    operators_owned: int
    weapons_owned: int
    showcase: list[Operator]
    read_at: float


@dataclass
class Account:
    """A member's own game card, read with their SKPORT token."""

    uid: str
    name: str
    operators: list[Operator]
    stamina: Optional[int]
    stamina_max: Optional[int]
    read_at: float
