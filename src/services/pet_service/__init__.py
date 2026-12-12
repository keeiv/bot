"""Companions: one per member, the same in every server.

A companion's needs and trips are settled from timestamps whenever its keeper
looks, so nothing here depends on a background task. Every public method is one
read-modify-write of the keeper's own document and is meant to run through
``run_storage``, which serializes them.
"""

from datetime import datetime
import os
import random
import time
from typing import Any, Callable, Optional

from src.services import pet_rules as rules
from src.services.pet_service.basics import BOSS_ENERGY
from src.services.pet_service.basics import BOSS_OWNER_XP
from src.services.pet_service.basics import CARE_PET_XP
from src.services.pet_service.basics import CARE_XP
from src.services.pet_service.basics import DAILY_COINS
from src.services.pet_service.basics import DAILY_XP
from src.services.pet_service.basics import DUEL_OWNER_XP
from src.services.pet_service.basics import NAME_RE
from src.services.pet_service.basics import PetError
from src.services.pet_service.basics import RENAME_COINS
from src.services.pet_service.basics import ROOT
from src.services.pet_service.basics import START_BAG
from src.services.pet_service.basics import START_COINS
from src.services.pet_service.basics import TZ
from src.services.pet_service.basics import valid_name
from src.services.pet_service.care import Care
from src.services.pet_service.growth import Growth
from src.services.pet_service.trips import Trips
from src.utils.document_store import read_document
from src.utils.document_store import write_document


class PetService(
    Care,
    Trips,
    Growth,
):
    def __init__(
        self,
        clock: Callable[[], float] = time.time,
        rng: Optional[random.Random] = None,
        root: str = ROOT,
    ) -> None:
        self.clock = clock
        self.rng = rng or random.Random()
        self.root = root

    # ── storage ───────────────────────────────────────────────────────
    def _path(self, name: str) -> str:
        return os.path.join(self.root, f"{name}.json")

    def _read(self, user_id: int) -> Optional[dict[str, Any]]:
        try:
            data = read_document(self._path(str(int(user_id))))
        except FileNotFoundError:
            return None
        if not isinstance(data, dict) or "pet" not in data:
            raise TypeError("Stored companion must be an object")
        return data

    def _write(self, user_id: int, data: dict[str, Any]) -> None:
        write_document(self._path(str(int(user_id))), data)
        pet = data["pet"]
        row = [
            pet["name"],
            pet["species"],
            pet["level"],
            bool(pet["mutated"]),
            rules.power_of(self._stats(pet)),
        ]
        index = self._index()
        if index.get(str(int(user_id))) != row:
            index[str(int(user_id))] = row
            write_document(self._path("_index"), index)

    def _index(self) -> dict[str, Any]:
        try:
            data = read_document(self._path("_index"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict):
            raise TypeError("Stored companion index must be an object")
        return data

    # ── time ──────────────────────────────────────────────────────────
    def _today(self, now: float) -> str:
        return datetime.fromtimestamp(now, TZ).strftime("%Y-%m-%d")

    @staticmethod
    def _away(pet: dict[str, Any], now: float) -> bool:
        return now - pet["cared"] >= rules.RUNAWAY_SECONDS

    def _settle(self, data: dict[str, Any], now: float) -> None:
        """Bring the needs up to ``now``. Time stands still for one that left."""
        pet = data["pet"]
        if self._away(pet, now):
            return
        hours = max(0.0, now - pet["at"]) / rules.HOUR
        pet["satiety"] = max(0.0, pet["satiety"] - rules.SATIETY_PER_HOUR * hours)
        pet["mood"] = max(0.0, pet["mood"] - rules.MOOD_PER_HOUR * hours)
        if not data.get("trip"):
            pet["energy"] = min(100.0, pet["energy"] + rules.ENERGY_PER_HOUR * hours)
        if pet.get("nap") and now >= pet["nap"]:
            pet["energy"] = min(100.0, pet["energy"] + rules.NAP_ENERGY)
            pet["nap"] = None
        pet["at"] = now

    def _open(
        self, user_id: int, *, touch: bool = True, allow_away: bool = False
    ) -> tuple[dict[str, Any], float]:
        data = self._read(user_id)
        if data is None:
            raise PetError("no_pet")
        now = self.clock()
        if self._away(data["pet"], now):
            if not allow_away:
                raise PetError("away")
        else:
            self._settle(data, now)
            if touch:
                data["pet"]["cared"] = now
        return data, now

    # ── derived numbers ───────────────────────────────────────────────
    @staticmethod
    def _stats(pet: dict[str, Any]) -> dict[str, int]:
        return rules.stats_of(
            pet["species"], pet["level"], pet["aptitudes"], pet["mutated"]
        )

    @staticmethod
    def _take(bag: dict[str, int], cost: dict[str, int]) -> None:
        short = {
            material: amount - bag.get(material, 0)
            for material, amount in cost.items()
            if bag.get(material, 0) < amount
        }
        if short:
            raise PetError("short", cost=cost, short=short)
        for material, amount in cost.items():
            bag[material] -= amount

    @staticmethod
    def _give(bag: dict[str, int], loot: dict[str, int]) -> None:
        for material, amount in loot.items():
            bag[material] = bag.get(material, 0) + amount

    @staticmethod
    def _owner_xp(data: dict[str, Any], amount: int) -> int:
        before = rules.owner_level(data["owner"]["xp"])[0]
        data["owner"]["xp"] += amount
        return rules.owner_level(data["owner"]["xp"])[0] - before

    @staticmethod
    def _pet_xp(pet: dict[str, Any], amount: int) -> dict[str, Any]:
        """Add experience up to the current cap; report levels, stage and cap."""
        cap = min(rules.level_cap(pet["breaks"]), rules.PET_XP_CAP)
        before, stage = pet["level"], rules.stage_of(pet["level"])
        pet["xp"] += max(0, amount)
        while pet["level"] < cap and pet["xp"] >= rules.pet_xp_to_next(pet["level"]):
            pet["xp"] -= rules.pet_xp_to_next(pet["level"])
            pet["level"] += 1
        capped = pet["level"] >= cap
        if capped:
            pet["xp"] = 0
        after = rules.stage_of(pet["level"])
        return {
            "levels": pet["level"] - before,
            "evolved": after if after > stage else None,
            "capped": capped,
        }

    # ── reading ───────────────────────────────────────────────────────
    def has_pet(self, user_id: int) -> bool:
        return self._read(user_id) is not None

    def view(self, user_id: int, *, touch: bool = True) -> dict[str, Any]:
        """Everything a panel shows. Looking in counts as company."""
        data, now = self._open(user_id, touch=touch, allow_away=True)
        if touch and not self._away(data["pet"], now):
            self._write(user_id, data)
        return self._snapshot(data, now)

    def _snapshot(self, data: dict[str, Any], now: float) -> dict[str, Any]:
        pet = data["pet"]
        level, into, needed = rules.owner_level(data["owner"]["xp"])
        stats = self._stats(pet)
        breaks = pet["breaks"]
        following = (
            rules.BREAKTHROUGHS[breaks] if breaks < len(rules.BREAKTHROUGHS) else None
        )
        cap = min(rules.level_cap(breaks), rules.PET_XP_CAP)
        return {
            "now": now,
            "pet": dict(pet),
            "stage": rules.stage_of(pet["level"]),
            "stats": stats,
            "power": rules.power_of(stats),
            "caps": rules.aptitude_caps(pet["nature"]),
            "xp_needed": (
                0 if pet["level"] >= cap else rules.pet_xp_to_next(pet["level"])
            ),
            "at_cap": pet["level"] >= cap and pet["level"] < rules.PET_MAX_LEVEL,
            "next_break": following,
            "away": self._away(pet, now),
            "trip": dict(data["trip"]) if data.get("trip") else None,
            "owner": {"level": level, "into": into, "needed": needed},
            "coins": data["owner"]["coins"],
            "bag": dict(data["bag"]),
            "daily_done": data["owner"].get("daily") == self._today(now),
            "streak": data["owner"].get("streak", 0),
            "bosses": (
                list(data.get("boss", {}).get("zones", []))
                if data.get("boss", {}).get("day") == self._today(now)
                else []
            ),
        }

    def ranking(self, user_ids: list[int], limit: int = 10) -> list[dict[str, Any]]:
        """The strongest companions among these members."""
        index = self._index()
        wanted = {int(user_id) for user_id in user_ids}
        rows = [
            {
                "user_id": int(uid),
                "name": row[0],
                "species": row[1],
                "level": row[2],
                "mutated": row[3],
                "power": row[4],
            }
            for uid, row in index.items()
            if int(uid) in wanted
        ]
        rows.sort(key=lambda row: (-row["power"], -row["level"], row["user_id"]))
        return rows[:limit]

    # ── beginning and coming home ─────────────────────────────────────
    def adopt(self, user_id: int, species: str, name: str) -> dict[str, Any]:
        if species not in rules.SPECIES:
            raise PetError("bad_species")
        name = valid_name(name)
        if self._read(user_id) is not None:
            raise PetError("has_pet")
        now = self.clock()
        nature = self.rng.choice(sorted(rules.NATURES))
        data = {
            "v": 1,
            "owner": {"xp": 0, "coins": START_COINS, "daily": "", "streak": 0},
            "pet": {
                "species": species,
                "name": name,
                "nature": nature,
                "aptitudes": rules.roll_aptitudes(nature, self.rng),
                "level": rules.PET_MIN_LEVEL,
                "xp": 0,
                "breaks": 0,
                "mutated": False,
                "satiety": 80.0,
                "mood": 80.0,
                "energy": 80.0,
                "at": now,
                "cared": now,
                "born": now,
                "nap": None,
                "fed": 0.0,
                "played": 0.0,
                "nature_at": None,
            },
            "bag": dict(START_BAG),
            "trip": None,
            "boss": {"day": "", "zones": []},
            "duel": {"day": "", "count": 0},
        }
        self._write(user_id, data)
        return self._snapshot(data, now)

    def recall(self, user_id: int) -> dict[str, Any]:
        """Call a companion that wandered off back home. It always comes."""
        data, now = self._open(user_id, allow_away=True)
        pet = data["pet"]
        if not self._away(pet, now):
            raise PetError("not_away")
        for need in ("satiety", "mood", "energy"):
            pet[need] = float(rules.RECALL_NEEDS)
        pet["at"] = pet["cared"] = now
        pet["nap"] = None
        self._write(user_id, data)
        return self._snapshot(data, now)

    def rename(self, user_id: int, name: str) -> dict[str, Any]:
        name = valid_name(name)
        data, now = self._open(user_id)
        if data["owner"]["coins"] < RENAME_COINS:
            raise PetError("no_coins", need=RENAME_COINS)
        data["owner"]["coins"] -= RENAME_COINS
        data["pet"]["name"] = name
        self._write(user_id, data)
        return self._snapshot(data, now)


__all__ = [
    "BOSS_ENERGY",
    "BOSS_OWNER_XP",
    "CARE_PET_XP",
    "CARE_XP",
    "DAILY_COINS",
    "DAILY_XP",
    "DUEL_OWNER_XP",
    "NAME_RE",
    "PetError",
    "PetService",
    "RENAME_COINS",
    "ROOT",
    "START_BAG",
    "START_COINS",
    "TZ",
    "valid_name",
]
