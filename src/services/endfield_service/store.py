"""Enka.Network's name tables, and reading its answers into models."""

import re
from typing import Any, Optional

from src.services.endfield_service.constants import ELEMENTS
from src.services.endfield_service.constants import GEAR_SLOTS
from src.services.endfield_service.constants import PROFESSIONS
from src.services.endfield_service.constants import REGIONS
from src.services.endfield_service.constants import SKILLS
from src.services.endfield_service.constants import SKPORT_ELEMENTS
from src.services.endfield_service.constants import SKPORT_PROFESSIONS
from src.services.endfield_service.constants import SKPORT_SKILLS
from src.services.endfield_service.constants import WEAPON_TYPES
from src.services.endfield_service.models import Account
from src.services.endfield_service.models import Operator
from src.services.endfield_service.models import Profile
from src.services.endfield_service.models import Weapon


def _pick(names: tuple[str, str], lang: str) -> str:
    return names[1] if lang == "en" else names[0]


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _text(value: Any, limit: int = 60) -> str:
    return " ".join(str(value or "").split())[:limit]


def _rarity(value: Any) -> int:
    """``{"key": "rarity_6"}``, ``{"value": "6"}`` or ``6`` -> 6."""
    if isinstance(value, dict):
        value = value.get("key") or value.get("value")
    found = re.search(r"(\d+)$", str(value or ""))
    return int(found.group(1)) if found else 0


class Store:
    """Enka.Network's tables: template id -> operator, weapon and gear names."""

    def __init__(self, tables: dict[str, Any]) -> None:
        self.avatars = tables["avatars"]
        self.weapons = tables["weapons"]
        self.equips = tables["equips"]
        self.locs = tables["locs"]
        self._english: Optional[dict[str, str]] = None

    def name(self, name_hash: Any, lang: str) -> str:
        table = self.locs.get("en" if lang == "en" else "zh-tw", {})
        return table.get(str(name_hash)) or self.locs.get("en", {}).get(
            str(name_hash), "?"
        )

    def translated(self, english: str, lang: str) -> str:
        """A name SKPORT gave in English, in the member's language."""
        if self._english is None:
            self._english = {v: k for k, v in self.locs.get("en", {}).items()}
        key = self._english.get(english)
        return self.name(key, lang) if key else english

    def account_operator(self, raw: dict[str, Any], lang: str) -> Optional[Operator]:
        """One entry of SKPORT's ``chars``."""
        data = raw.get("charData") or {}
        english = _text(data.get("name"), 40)
        if not english:
            return None
        hash_of_name = (self._english or {}).get(english)
        avatar = next(
            (
                a
                for a in self.avatars.values()
                if hash_of_name is not None and a.get("NameHash") == hash_of_name
            ),
            {},
        )
        element = SKPORT_ELEMENTS.get(
            str((data.get("property") or {}).get("value")), ""
        )
        profession = SKPORT_PROFESSIONS.get(
            str((data.get("profession") or {}).get("value")), ""
        )
        weapon_type = avatar.get("WeaponType", "")
        weapon = None
        raw_weapon = raw.get("weapon") or {}
        weapon_data = raw_weapon.get("weaponData") or {}
        if weapon_data:
            weapon = Weapon(
                name=self.translated(_text(weapon_data.get("name"), 40), lang),
                rarity=_rarity(weapon_data.get("rarity")),
                level=_int(raw_weapon.get("level")),
                potential=_int(raw_weapon.get("refineLevel")),
            )
        pieces: dict[str, int] = {}
        for slot in GEAR_SLOTS:
            suit = ((raw.get(slot) or {}).get("equipData") or {}).get("suit") or {}
            if suit.get("name"):
                name = self.translated(_text(suit["name"], 40), lang)
                pieces[name] = pieces.get(name, 0) + 1
        user_skills = raw.get("userSkills") or {}
        skills = []
        for skill in data.get("skills") or []:
            if not isinstance(skill, dict):
                continue
            kind = SKPORT_SKILLS.get(str((skill.get("type") or {}).get("key")))
            if kind:
                level = (user_skills.get(str(skill.get("id"))) or {}).get("level", 1)
                skills.append((_pick(SKILLS[kind], lang), _int(level)))
        return Operator(
            name=self.translated(english, lang),
            rarity=_rarity(data.get("rarity")),
            element=_pick(ELEMENTS.get(element, (element, element)), lang),
            profession=_pick(
                PROFESSIONS.get(profession, (profession, profession)), lang
            ),
            weapon_type=_pick(
                WEAPON_TYPES.get(weapon_type, (weapon_type, weapon_type)), lang
            ),
            level=_int(raw.get("level")),
            potential=_int(raw.get("potentialLevel")),
            weapon=weapon,
            sets=sorted(pieces.items(), key=lambda item: -item[1]),
            skills=skills,
        )

    def operator(self, raw: dict[str, Any], lang: str) -> Optional[Operator]:
        avatar = self.avatars.get(str(raw.get("templateId")))
        if not avatar:
            return None  # an operator newer than the store: left out, not guessed
        weapon = None
        raw_weapon = raw.get("weapon") or {}
        meta = self.weapons.get(str(raw_weapon.get("templateId")))
        if meta:
            weapon = Weapon(
                name=self.name(meta.get("NameHash"), lang),
                rarity=_int(meta.get("Rarity")),
                level=_int(raw_weapon.get("weaponLv")),
                potential=_int(raw_weapon.get("refineLv")),
            )
        pieces: dict[str, int] = {}
        items = self.equips.get("Items", {})
        suits = self.equips.get("Suits", {})
        for slot in raw.get("equip") or []:
            item = items.get(str((slot.get("value") or {}).get("templateid")))
            suit = suits.get(str((item or {}).get("SuitId")))
            if suit:
                set_name = self.name(suit.get("NameHash"), lang)
                pieces[set_name] = pieces.get(set_name, 0) + 1
        skills = []
        for info in (raw.get("skillInfo") or {}).get("levelInfo") or []:
            kind = str(info.get("skillId", "")).rsplit("_", 1)[-1]
            if kind in SKILLS:
                skills.append((_pick(SKILLS[kind], lang), _int(info.get("skillLevel"))))
        element = avatar.get("Element", "")
        profession = avatar.get("Profession", "")
        weapon_type = avatar.get("WeaponType", "")
        return Operator(
            name=self.name(avatar.get("NameHash"), lang),
            rarity=_int(avatar.get("Rarity")),
            element=_pick(ELEMENTS.get(element, (element, element)), lang),
            profession=_pick(
                PROFESSIONS.get(profession, (profession, profession)), lang
            ),
            weapon_type=_pick(
                WEAPON_TYPES.get(weapon_type, (weapon_type, weapon_type)), lang
            ),
            level=_int(raw.get("level")),
            potential=_int(raw.get("potentialLevel")),
            weapon=weapon,
            sets=sorted(pieces.items(), key=lambda item: -item[1]),
            skills=skills,
        )


def parse(data: dict[str, Any], store: Store, lang: str, read_at: float) -> Profile:
    info = data.get("playerInfo") or {}
    card = info.get("businessCard") or {}
    counts = card.get("statistic") or {}
    region = str(data.get("region") or "")
    return Profile(
        uid=str(data.get("uid") or card.get("platformRoleId") or ""),
        name=_text(card.get("name"), 40),
        region=_pick(REGIONS.get(region, (region, region)), lang),
        signature=_text(card.get("signature"), 100),
        adventure_level=_int(card.get("adventureLevel")),
        world_level=_int(card.get("worldLevel")),
        operators_owned=_int(counts.get("charNum")),
        weapons_owned=_int(counts.get("weaponNum")),
        showcase=[
            op
            for raw in info.get("charData") or []
            if (op := store.operator(raw, lang)) is not None
        ],
        read_at=read_at,
    )


def parse_account(
    detail: dict[str, Any], store: Store, lang: str, uid: str, name: str, read_at: float
) -> Account:
    store.translated("", lang)  # builds the English names
    operators = [
        op
        for raw in detail.get("chars") or []
        if isinstance(raw, dict)
        and (op := store.account_operator(raw, lang)) is not None
    ]
    operators.sort(key=lambda op: (-op.rarity, -op.level, op.name))
    dungeon = detail.get("dungeon") or {}
    return Account(
        uid=uid,
        name=_text(name, 40),
        operators=operators,
        stamina=_int(dungeon["curStamina"]) if "curStamina" in dungeon else None,
        stamina_max=_int(dungeon["maxStamina"]) if "maxStamina" in dungeon else None,
        read_at=read_at,
    )
