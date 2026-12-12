"""Abyss, Memory of Chaos and the other challenge records."""

import asyncio
from typing import Any

from src.services.text_converter import to_traditional_chinese
from src.utils.i18n import text as tx


class ChallengeLookups:
    """Challenge records of each game."""

    async def get_abyss_stats(
        self, discord_user_id: int, game_str: str
    ) -> dict[Any, Any]:
        """Spiral Abyss data (the current cycle)."""
        client = self.get_client(discord_user_id)
        user_data = self._accounts[str(discord_user_id)]

        uids = [
            acc["uid"]
            for acc in user_data.get("game_accounts", [])
            if self.map_game_biz_to_str(acc["game_biz"]) == game_str
        ]
        uid = int(uids[0]) if uids else None
        if not uid:
            raise ValueError(
                tx("genshin_service.no_linked_account_was_found", v0=(game_str))
            )

        if game_str == "genshin":
            abyss = await client.get_spiral_abyss(uid, previous=False)
            return {
                "total_battles": abyss.total_battles,
                "total_wins": abyss.total_wins,
                "total_stars": abyss.total_stars,
                "max_floor": abyss.max_floor,
                "is_unlock": abyss.unlocked,
            }
        elif game_str == "starrail":
            try:
                challenge, pf, shadow, anomaly = await asyncio.gather(
                    client.get_starrail_challenge(uid, previous=False),
                    client.get_starrail_pure_fiction(uid, previous=False),
                    client.get_apocalyptic_shadow(uid, previous=False),
                    client.get_anomaly_arbitration(uid, previous=False),
                    return_exceptions=True,
                )
            except Exception as e:
                raise e

            moc_stars = (
                challenge.total_stars
                if not isinstance(challenge, BaseException)
                and challenge is not None
                and getattr(challenge, "has_data", False)
                else 0
            )
            moc_max = (
                challenge.max_floor
                if not isinstance(challenge, BaseException)
                and challenge is not None
                and getattr(challenge, "has_data", False)
                and challenge.max_floor
                else tx("genshin_service.no_data")
            )
            moc_name = (
                challenge.name
                if not isinstance(challenge, BaseException)
                and challenge is not None
                and getattr(challenge, "has_data", False)
                else tx("genshin_service.memory_of_chaos")
            )

            pf_stars = (
                pf.total_stars
                if not isinstance(pf, BaseException)
                and pf is not None
                and getattr(pf, "has_data", False)
                else 0
            )
            pf_max = (
                pf.max_floor
                if not isinstance(pf, BaseException)
                and pf is not None
                and getattr(pf, "has_data", False)
                and pf.max_floor
                else tx("genshin_service.no_data")
            )
            pf_name = (
                pf.name
                if not isinstance(pf, BaseException)
                and pf is not None
                and getattr(pf, "has_data", False)
                else tx("genshin_service.pure_fiction")
            )

            shadow_stars = (
                shadow.total_stars
                if not isinstance(shadow, BaseException)
                and shadow is not None
                and getattr(shadow, "has_data", False)
                else 0
            )
            shadow_max = (
                shadow.max_floor
                if not isinstance(shadow, BaseException)
                and shadow is not None
                and getattr(shadow, "has_data", False)
                and shadow.max_floor
                else tx("genshin_service.no_data")
            )

            shadow_name = tx("genshin_service.apocalyptic_shadow")
            if (
                not isinstance(shadow, BaseException)
                and shadow is not None
                and getattr(shadow, "has_data", False)
            ):
                if hasattr(shadow, "seasons") and shadow.seasons:
                    shadow_name = shadow.seasons[0].name

            # Anomaly Arbitration (異相仲裁)
            anomaly_stars_val: int | str = 0
            anomaly_max = tx("genshin_service.no_data")
            anomaly_name = tx("genshin_service.anomaly_arbitration")

            anomaly_record = None
            if (
                not isinstance(anomaly, BaseException)
                and anomaly is not None
                and hasattr(anomaly, "records")
                and anomaly.records
            ):
                for r in anomaly.records:
                    if getattr(r.season, "status", "") == "active":
                        anomaly_record = r
                        break
                if not anomaly_record:
                    anomaly_record = anomaly.records[0]

            if anomaly_record and getattr(anomaly_record, "has_data", False):
                boss_stars = getattr(anomaly_record, "boss_stars", 0)
                mini_boss_stars = getattr(anomaly_record, "mini_boss_stars", 0)
                total_stars = boss_stars + mini_boss_stars

                anomaly_stars_val = tx(
                    "genshin_service.knight_boss",
                    v0=(total_stars),
                    v1=(mini_boss_stars),
                    v2=(boss_stars),
                )

                boss_rec = getattr(anomaly_record, "boss_record", None)
                if boss_rec and getattr(boss_rec, "has_data", False):
                    boss_name = getattr(
                        anomaly_record.boss, "name", tx("genshin_service.boss")
                    )
                    anomaly_max = tx("genshin_service.boss_defeated", v0=(boss_name))
                else:
                    cleared_minis = sum(
                        1
                        for m in getattr(anomaly_record, "mini_boss_records", [])
                        if getattr(m, "has_data", False)
                    )
                    anomaly_max = tx(
                        "genshin_service.knight_challenge_in_progress_3",
                        v0=(cleared_minis),
                    )

                if (
                    hasattr(anomaly_record.season, "name")
                    and anomaly_record.season.name
                ):
                    anomaly_name = anomaly_record.season.name

            return {
                "moc_name": to_traditional_chinese(moc_name),
                "moc_stars": moc_stars,
                "moc_max": to_traditional_chinese(moc_max),
                "pf_name": to_traditional_chinese(pf_name),
                "pf_stars": pf_stars,
                "pf_max": to_traditional_chinese(pf_max),
                "shadow_name": to_traditional_chinese(shadow_name),
                "shadow_stars": shadow_stars,
                "shadow_max": to_traditional_chinese(shadow_max),
                "anomaly_name": to_traditional_chinese(anomaly_name),
                "anomaly_stars": anomaly_stars_val,
                "anomaly_max": to_traditional_chinese(anomaly_max),
            }
        elif game_str == "zzz":
            zzz_data = await client.get_zzz_user(uid)
            return {
                "shiyu_defense": (
                    zzz_data.stats.shiyu_defense_frontiers
                    if zzz_data.stats
                    else tx("audit_log.unknown")
                ),
            }
        else:
            raise ValueError(tx("genshin_service.this_game_is_unsupported_or_abyss"))
