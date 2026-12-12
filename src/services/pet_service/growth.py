"""Breakthroughs, training, natures, mutations, the shop and duels."""

from typing import Any, Optional

from src.services import pet_rules as rules
from src.services.pet_service.basics import DUEL_OWNER_XP
from src.services.pet_service.basics import PetError


class Growth:
    """Getting stronger, the shop and duels."""

    # ── raising ───────────────────────────────────────────────────────
    def breakthrough(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        pet = data["pet"]
        if pet["breaks"] >= len(rules.BREAKTHROUGHS):
            raise PetError("max_level")
        step = rules.BREAKTHROUGHS[pet["breaks"]]
        if pet["level"] < step.at:
            raise PetError("level_low", need=step.at)
        if rules.owner_level(data["owner"]["xp"])[0] < step.owner:
            raise PetError("owner_low", need=step.owner)
        self._take(data["bag"], step.cost)
        pet["breaks"] += 1
        if step.late:
            pet["level"] = min(rules.PET_MAX_LEVEL, pet["level"] + rules.LATE_STEP)
        pet["xp"] = 0
        self._write(user_id, data)
        return {
            "late": step.late,
            "cap": rules.level_cap(pet["breaks"]),
            "view": self._snapshot(data, now),
        }

    def train(self, user_id: int, stat: str) -> dict[str, Any]:
        if stat not in rules.STATS:
            raise PetError("bad_stat")
        data, now = self._open(user_id)
        pet = data["pet"]
        value = pet["aptitudes"][stat]
        cap = rules.aptitude_caps(pet["nature"])[stat]
        if value >= cap:
            raise PetError("aptitude_max", cap=cap)
        self._take(data["bag"], rules.training_cost(value))
        pet["aptitudes"][stat] = value + 1
        self._write(user_id, data)
        return {
            "stat": stat,
            "value": value + 1,
            "cap": cap,
            "view": self._snapshot(data, now),
        }

    def change_nature(
        self, user_id: int, nature: Optional[str] = None
    ) -> dict[str, Any]:
        """Re-roll the nature, or choose one for two Streamsilver more."""
        if nature is not None and nature not in rules.NATURES:
            raise PetError("bad_nature")
        data, now = self._open(user_id)
        pet = data["pet"]
        if nature == pet["nature"]:
            raise PetError("same_nature")
        if pet["nature_at"] and now - pet["nature_at"] < rules.NATURE_COOLDOWN:
            raise PetError(
                "nature_cooldown", until=int(pet["nature_at"] + rules.NATURE_COOLDOWN)
            )
        cost = dict(rules.NATURE_COST)
        if nature is not None:
            cost.update(rules.NATURE_PICK_COST)
        self._take(data["bag"], cost)
        before = pet["nature"]
        pet["nature"] = nature or self.rng.choice(
            sorted(name for name in rules.NATURES if name != before)
        )
        pet["aptitudes"] = rules.refit_aptitudes(pet["aptitudes"], pet["nature"])
        pet["nature_at"] = now
        self._write(user_id, data)
        return {"before": before, "view": self._snapshot(data, now)}

    def mutate(self, user_id: int) -> dict[str, Any]:
        data, now = self._open(user_id)
        pet = data["pet"]
        if pet["mutated"]:
            raise PetError("mutated")
        if pet["level"] < rules.MUTATION_LEVEL:
            raise PetError("level_low", need=rules.MUTATION_LEVEL)
        self._take(data["bag"], rules.MUTATION_COST)
        pet["mutated"] = True
        self._write(user_id, data)
        return {"view": self._snapshot(data, now)}

    def buy(self, user_id: int, material: str, amount: int) -> dict[str, Any]:
        if material not in rules.SHOP or not 1 <= amount <= 99:
            raise PetError("bad_purchase")
        data, now = self._open(user_id)
        price = rules.SHOP[material] * amount
        if data["owner"]["coins"] < price:
            raise PetError("no_coins", need=price)
        data["owner"]["coins"] -= price
        self._give(data["bag"], {material: amount})
        self._write(user_id, data)
        return {"price": price, "view": self._snapshot(data, now)}

    # ── friendly duels ────────────────────────────────────────────────
    def duel(self, user_id: int, other_id: int) -> dict[str, Any]:
        """Fight another member's companion. Theirs is only read, never changed."""
        if int(user_id) == int(other_id):
            raise PetError("duel_self")
        data, now = self._open(user_id)
        other = self._read(other_id)
        if other is None:
            raise PetError("duel_no_pet")
        if self._away(other["pet"], now):
            raise PetError("duel_away")
        mine, theirs = data["pet"], other["pet"]
        fight = rules.battle(
            rules.Fighter(mine["name"], mine["species"], self._stats(mine)),
            rules.Fighter(theirs["name"], theirs["species"], self._stats(theirs)),
            self.rng,
        )
        today = self._today(now)
        if data["duel"].get("day") != today:
            data["duel"] = {"day": today, "count": 0}
        data["duel"]["count"] += 1
        rewarded = data["duel"]["count"] <= rules.DUELS_WITH_REWARD
        levels = self._owner_xp(data, DUEL_OWNER_XP) if rewarded else 0
        self._write(user_id, data)
        return {
            "won": fight["winner"] == 0,
            "fight": fight,
            "rewarded": rewarded,
            "owner_levels": levels,
            "mine": self._snapshot(data, now),
            "theirs": self._snapshot(other, now),
        }
