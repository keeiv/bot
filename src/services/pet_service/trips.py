"""Expeditions and boss challenges."""

import random
from typing import Any

from src.services import pet_rules as rules
from src.services.pet_service.basics import BOSS_ENERGY
from src.services.pet_service.basics import BOSS_OWNER_XP
from src.services.pet_service.basics import PetError


class Trips:
    """Expeditions and bosses."""

    # ── expeditions ───────────────────────────────────────────────────
    def _zone(self, data: dict[str, Any], zone_id: str) -> rules.Zone:
        zone = rules.ZONES.get(zone_id)
        if zone is None:
            raise PetError("bad_zone")
        if rules.owner_level(data["owner"]["xp"])[0] < zone.owner:
            raise PetError("zone_locked", need=zone.owner)
        return zone

    def _fit(self, data: dict[str, Any], energy: int) -> float:
        """Refuse a sulking or worn-out companion; return its condition factor."""
        pet = data["pet"]
        if (pet["satiety"] + pet["mood"]) / 2 < rules.SULK_BELOW:
            raise PetError("sulking")
        if pet["energy"] < energy:
            raise PetError("tired")
        return rules.condition_factor(pet["satiety"], pet["mood"])

    def depart(self, user_id: int, zone_id: str, hours: float) -> dict[str, Any]:
        data, now = self._open(user_id)
        self._busy(data, now)
        zone = self._zone(data, zone_id)
        if hours not in rules.TRIPS:
            raise PetError("bad_trip")
        units, energy = rules.TRIPS[hours]
        condition = self._fit(data, energy)
        pet = data["pet"]
        pet["energy"] -= energy
        strength = rules.strength_factor(
            rules.power_of(self._stats(pet)), zone.difficulty
        )
        # The outcome is fixed when the trip begins, so it cannot be re-rolled.
        data["trip"] = {
            "zone": zone_id,
            "hours": hours,
            "units": units,
            "factor": round(condition * strength, 4),
            "started": now,
            "ends": now + hours * rules.HOUR,
            "seed": self.rng.getrandbits(48),
        }
        self._write(user_id, data)
        return self._snapshot(data, now)

    def collect(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        trip = data.get("trip")
        if not trip:
            raise PetError("no_trip")
        if now < trip["ends"]:
            raise PetError("on_trip", until=int(trip["ends"]))
        zone = rules.ZONES[trip["zone"]]
        rng = random.Random(trip["seed"])
        loot = rules.roll_loot(zone, trip["units"], trip["factor"], rng)
        coins = round(zone.coins * trip["units"] * trip["factor"])
        self._give(data["bag"], loot)
        data["owner"]["coins"] += coins
        result = self._pet_xp(
            data["pet"], round(zone.xp * trip["units"] * trip["factor"])
        )
        result["owner_levels"] = self._owner_xp(
            data, round(rules.OWNER_XP_PER_UNIT * trip["units"])
        )
        data["trip"] = None
        self._write(user_id, data)
        result.update(
            zone=trip["zone"], loot=loot, coins=coins, view=self._snapshot(data, now)
        )
        return result

    def challenge(self, user_id: int, zone_id: str) -> dict[str, Any]:
        """Fight a zone's guardian; the first win of a day pays out."""
        data, now = self._open(user_id)
        self._busy(data, now)
        zone = self._zone(data, zone_id)
        today = self._today(now)
        if data["boss"].get("day") != today:
            data["boss"] = {"day": today, "zones": []}
        if zone_id in data["boss"]["zones"]:
            raise PetError("boss_done")
        condition = self._fit(data, BOSS_ENERGY)
        pet = data["pet"]
        pet["energy"] -= BOSS_ENERGY
        fight = rules.battle(
            rules.Fighter(pet["name"], pet["species"], self._stats(pet)),
            rules.boss_of(zone_id),
            self.rng,
        )
        result: dict[str, Any] = {"won": fight["winner"] == 0, "fight": fight}
        if result["won"]:
            data["boss"]["zones"].append(zone_id)
            factor = rules.BOSS_BONUS * condition
            loot = rules.roll_loot(zone, rules.BOSS_UNITS, factor, self.rng)
            coins = round(zone.coins * rules.BOSS_UNITS)
            self._give(data["bag"], loot)
            data["owner"]["coins"] += coins
            result.update(self._pet_xp(pet, zone.xp * 2), loot=loot, coins=coins)
            result["owner_levels"] = self._owner_xp(data, BOSS_OWNER_XP)
        self._write(user_id, data)
        result.update(zone=zone_id, view=self._snapshot(data, now))
        return result
