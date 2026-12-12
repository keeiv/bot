"""Game statistics and character rosters."""

import asyncio
import logging
from typing import Any, Optional

import genshin
import pydantic

from src.services.genshin_service.parsing import _each
from src.services.genshin_service.parsing import _readable
from src.utils.i18n import text as tx

logger = logging.getLogger(__name__)


class RecordLookups:
    """Statistics and rosters."""

    async def get_stats(
        self, discord_user_id: int, game_str: str, uid: Optional[int] = None
    ) -> dict[Any, Any]:
        """The user's game statistics (uid: an account of the member's on another server)."""
        client = self.get_client(discord_user_id)
        user_data = self._accounts[str(discord_user_id)]
        uid = self._pick_uid(discord_user_id, game_str, uid)
        # genshin.py picks the account's server from this UID (Honkai Impact 3rd does not derive the server from the UID)
        client.uids[self._get_game_enum(game_str)] = uid

        if game_str == "genshin":
            try:
                data = await client.get_genshin_user(uid)
            except pydantic.ValidationError:
                index, listed = await asyncio.gather(
                    client._request_genshin_record("index", uid),
                    client._request_genshin_record(
                        "character/list", uid, method="POST"
                    ),
                )
                stats_model = genshin.models.GenshinUserStats
                data = stats_model(
                    **_readable(stats_model, {**index, **listed}, "list")
                )
            return {
                "nickname": data.info.nickname,
                "level": data.info.level,
                "days_active": data.stats.days_active,
                "achievements": data.stats.achievements,
                "characters": len(data.characters),
                "chests_opened": (
                    data.stats.common_chests
                    + data.stats.exquisite_chests
                    + data.stats.precious_chests
                    + data.stats.luxurious_chests
                    + data.stats.remarkable_chests
                ),
                "teapot_level": data.teapot.level if data.teapot else 0,
            }
        elif game_str == "starrail":
            try:
                starrail_data = await client.get_starrail_user(uid)
            except pydantic.ValidationError:
                index, basic = await asyncio.gather(
                    client._request_starrail_record("index", uid),
                    client._request_starrail_record("role/basicInfo", uid),
                )
                raw = {**index, "info": genshin.models.StarRailUserInfo(**basic)}
                stats_model = genshin.models.StarRailUserStats
                starrail_data = stats_model(
                    **_readable(stats_model, raw, "avatar_list")
                )
            return {
                "nickname": starrail_data.info.nickname,
                "level": starrail_data.info.level,
                "days_active": starrail_data.stats.active_days,
                "achievements": starrail_data.stats.achievement_num,
                "characters": starrail_data.stats.avatar_num,
                "chests_opened": starrail_data.stats.chest_num,
            }
        elif game_str == "zzz":
            try:
                zzz_data = await client.get_zzz_user(uid)
            except pydantic.ValidationError:
                raw = await client._request_zzz_record("index", uid)
                stats_model = genshin.models.ZZZUserStats
                raw = _readable(stats_model, raw, "avatar_list", clear=("buddy_list",))
                zzz_data = stats_model(**_readable(stats_model, raw, "buddy_list"))
            acc_info = next(
                (
                    acc
                    for acc in user_data.get("game_accounts", [])
                    if int(acc["uid"]) == uid
                ),
                None,
            )
            nickname = acc_info["nickname"] if acc_info else tx("audit_log.unknown")
            level = acc_info["level"] if acc_info else 0
            return {
                "nickname": nickname,
                "level": level,
                "days_active": zzz_data.stats.active_days,
                "achievements": zzz_data.stats.achievement_count,
                "characters": zzz_data.stats.character_num,
                "bangboo_obtained": zzz_data.stats.bangboo_obtained,
            }
        elif game_str == "honkai":
            honkai_data = await client.get_honkai_user(uid)
            return {
                "nickname": honkai_data.info.nickname,
                "level": honkai_data.info.level,
                "days_active": honkai_data.stats.active_days,
                "characters": honkai_data.stats.battlesuits,
            }
        else:
            raise ValueError(tx("genshin_service.unsupported_game_type_fdbb37"))

    async def get_roster(
        self, discord_user_id: int, game_str: str, uid: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """The characters and gear owned (for the AI's team suggestions), highest level first."""
        client = self.get_client(discord_user_id)
        uid = self._pick_uid(discord_user_id, game_str, uid)
        # genshin.py picks the account's server from this UID (Honkai Impact 3rd does not derive the server from the UID)
        client.uids[self._get_game_enum(game_str)] = uid

        def sets(names) -> list[str]:
            counts: dict[str, int] = {}
            for name in names:
                counts[name] = counts.get(name, 0) + 1
            return [f"{count}x {name}" for name, count in counts.items()]

        roster = []
        if game_str == "genshin":
            try:
                data = await client.get_genshin_detailed_characters(uid)
            except pydantic.ValidationError:
                raw = await client.get_genshin_detailed_characters(
                    uid, return_raw_data=True
                )
                detail_model = genshin.models.GenshinDetailCharacters
                data = detail_model(**_readable(detail_model, raw, "list"))
            for char in data.characters:
                weapon = char.weapon
                roster.append(
                    {
                        "name": char.name,
                        "kind": char.element,
                        "rarity": f"{char.rarity}★",
                        "level": char.level,
                        "rank": f"C{char.constellation}",
                        "gear": f"{weapon.name} R{weapon.refinement} Lv{weapon.level}",
                        "sets": sets(a.set.name for a in char.artifacts),
                    }
                )
        elif game_str == "starrail":
            try:
                data = await client.get_starrail_characters(uid)
            except pydantic.ValidationError:
                raw = await client._request_starrail_record(
                    "avatar/info", uid, payload={"need_wiki": "true"}
                )
                detail_model = genshin.models.StarRailDetailCharacterResponse
                data = detail_model(**_readable(detail_model, raw, "avatar_list"))
            for char in data.avatar_list:
                cone = char.equip
                roster.append(
                    {
                        "name": char.name,
                        "kind": f"{char.element.title()} / {char.path.name.replace('_', ' ').title()}",
                        "rarity": f"{char.rarity}★",
                        "level": char.level,
                        "rank": f"E{char.rank}",
                        "gear": (
                            f"{cone.name} S{cone.rank} Lv{cone.level}" if cone else None
                        ),
                        "sets": [
                            f"{len(char.relics)} relics",
                            f"{len(char.ornaments)} ornaments",
                        ],
                    }
                )
        elif game_str == "zzz":
            try:
                agents = await client.get_zzz_agents(uid)
            except pydantic.ValidationError:
                raw = await client._request_zzz_record("avatar/basic", uid)
                agents = _each(genshin.models.ZZZPartialAgent, raw["avatar_list"])
            # one request per agent (genshin.py does the same), so one it cannot read
            # is skipped alone
            details = await asyncio.gather(
                *(client.get_zzz_agent_info(a.id, uid=uid) for a in agents),
                return_exceptions=True,
            )
            full = []
            for detail in details:
                if isinstance(detail, pydantic.ValidationError):
                    logger.info("略過一位 genshin.py 還讀不懂的絕區零代理人")
                elif isinstance(detail, BaseException):
                    raise detail
                else:
                    full.append(detail)
            for agent in full:
                engine = agent.w_engine
                roster.append(
                    {
                        "name": agent.name,
                        "kind": f"{agent.element.name.title()} / {agent.specialty.name.title()}",
                        "rarity": agent.rarity,
                        "level": agent.level,
                        "rank": f"M{agent.rank}",
                        "gear": (
                            f"{engine.name} P{engine.refinement} Lv{engine.level}"
                            if engine
                            else None
                        ),
                        "sets": sets(d.set_effect.name for d in agent.discs),
                    }
                )
        else:
            raise ValueError(tx("genshin_service.unsupported_game_type_fdbb37"))
        roster.sort(key=lambda char: -char["level"])
        return roster
