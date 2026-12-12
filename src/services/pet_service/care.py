"""Looking after a companion: feeding, playing, naps and the daily gift."""

from typing import Any

from src.services import pet_rules as rules
from src.services.pet_service.basics import CARE_PET_XP
from src.services.pet_service.basics import CARE_XP
from src.services.pet_service.basics import DAILY_COINS
from src.services.pet_service.basics import DAILY_XP
from src.services.pet_service.basics import FEED_MOOD
from src.services.pet_service.basics import FEED_SATIETY
from src.services.pet_service.basics import PetError
from src.services.pet_service.basics import PLAY_ENERGY
from src.services.pet_service.basics import PLAY_MOOD


class Care:
    """Feeding, playing, naps and the daily gift."""

    # ── care ──────────────────────────────────────────────────────────
    def _busy(self, data: dict[str, Any], now: float) -> None:
        if data.get("trip"):
            raise PetError("on_trip", until=int(data["trip"]["ends"]))
        if data["pet"].get("nap"):
            raise PetError("napping", until=int(data["pet"]["nap"]))

    def _care(
        self, user_id: int, data: dict[str, Any], now: float, pet_xp: int
    ) -> dict[str, Any]:
        result = self._pet_xp(data["pet"], pet_xp)
        result["owner_levels"] = self._owner_xp(data, CARE_XP)
        self._write(user_id, data)
        result["view"] = self._snapshot(data, now)
        return result

    def feed(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        pet = data["pet"]
        self._busy(data, now)
        if now - pet["fed"] < rules.CARE_COOLDOWN:
            raise PetError("too_soon", until=int(pet["fed"] + rules.CARE_COOLDOWN))
        if pet["satiety"] >= 95:
            raise PetError("full")
        pet["satiety"] = min(100.0, pet["satiety"] + FEED_SATIETY)
        pet["mood"] = min(100.0, pet["mood"] + FEED_MOOD)
        pet["fed"] = now
        return self._care(user_id, data, now, CARE_PET_XP)

    def play(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        pet = data["pet"]
        self._busy(data, now)
        if now - pet["played"] < rules.CARE_COOLDOWN:
            raise PetError("too_soon", until=int(pet["played"] + rules.CARE_COOLDOWN))
        if pet["energy"] < PLAY_ENERGY:
            raise PetError("tired")
        pet["energy"] -= PLAY_ENERGY
        pet["mood"] = min(100.0, pet["mood"] + PLAY_MOOD)
        pet["played"] = now
        return self._care(user_id, data, now, CARE_PET_XP)

    def nap(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        pet = data["pet"]
        self._busy(data, now)
        if pet["energy"] >= 90:
            raise PetError("rested")
        pet["nap"] = now + rules.NAP_SECONDS
        return self._care(user_id, data, now, 0)

    def daily(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        owner, today = data["owner"], self._today(now)
        if owner.get("daily") == today:
            raise PetError("daily_done")
        yesterday = self._today(now - rules.DAY)
        owner["streak"] = (
            owner.get("streak", 0) + 1 if owner["daily"] == yesterday else 1
        )
        owner["daily"] = today
        coins = DAILY_COINS + 10 * min(owner["streak"], 7)
        owner["coins"] += coins
        loot = {rules.FROST: 2} if owner["streak"] % 7 == 0 else {}
        self._give(data["bag"], loot)
        levels = self._owner_xp(data, DAILY_XP)
        self._write(user_id, data)
        return {
            "coins": coins,
            "loot": loot,
            "streak": owner["streak"],
            "owner_levels": levels,
            "view": self._snapshot(data, now),
        }
