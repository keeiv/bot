"""Real-time notes and gift codes."""

from typing import Any, Optional

import genshin

from src.utils.i18n import text as tx


class DailyLookups:
    """Notes and gift codes."""

    async def get_notes(
        self, discord_user_id: int, game_str: str, uid: Optional[int] = None
    ) -> dict[Any, Any]:
        """The real-time notes of a game (uid: an account of the member's on another server)."""
        client = self.get_client(discord_user_id)
        uid = self._pick_uid(discord_user_id, game_str, uid)
        # genshin.py picks the account's server from this UID (Honkai Impact 3rd does not derive the server from the UID)
        client.uids[self._get_game_enum(game_str)] = uid

        if game_str == "genshin":
            notes = await client.get_genshin_notes(uid)
            return {
                "type": "genshin",
                "uid": uid,
                "current_resin": notes.current_resin,
                "max_resin": notes.max_resin,
                "resin_recovery": self._timedelta_to_seconds(
                    notes.remaining_resin_recovery_time
                ),  # int (seconds)
                "current_currency": notes.current_realm_currency,
                "max_currency": notes.max_realm_currency,
                "currency_recovery": self._timedelta_to_seconds(
                    notes.remaining_realm_currency_recovery_time
                ),
                "commissions": notes.completed_commissions,
                "max_commissions": notes.max_commissions,
                "commission_reward_claimed": notes.claimed_commission_reward,
                "weekly_boss_discounts": notes.remaining_resin_discounts,
                "max_weekly_boss_discounts": notes.max_resin_discounts,
                "expeditions": [
                    {
                        "character": getattr(exp, "character_icon", ""),
                        "status": getattr(exp, "status", ""),
                        "remained": self._timedelta_to_seconds(
                            getattr(exp, "remaining_time", 0)
                        ),
                    }
                    for exp in notes.expeditions
                ],
                "max_expeditions": notes.max_expeditions,
                "transformer_recovery": self._format_transformer_time(
                    notes.remaining_transformer_recovery_time
                ),
            }
        elif game_str == "starrail":
            starrail_notes = await client.get_starrail_notes(uid)
            return {
                "type": "starrail",
                "uid": uid,
                "current_stamina": starrail_notes.current_stamina,
                "max_stamina": starrail_notes.max_stamina,
                "stamina_recovery": self._timedelta_to_seconds(
                    starrail_notes.stamina_recover_time
                ),
                "reserve_stamina": starrail_notes.current_reserve_stamina,
                "train_score": starrail_notes.current_train_score,
                "max_train_score": starrail_notes.max_train_score,
                "rogue_score": starrail_notes.current_rogue_score,
                "max_rogue_score": starrail_notes.max_rogue_score,
                "expeditions": [
                    {
                        "name": getattr(exp, "name", ""),
                        "remained": self._timedelta_to_seconds(
                            getattr(exp, "remaining_time", 0)
                        ),
                    }
                    for exp in starrail_notes.expeditions
                ],
                "max_expeditions": starrail_notes.total_expedition_num,
            }
        elif game_str == "zzz":
            zzz_notes = await client.get_zzz_notes(uid)
            # battery_charge is BatteryCharge object with (current, max, seconds_till_full)
            battery = getattr(zzz_notes, "battery_charge", None)
            video = getattr(zzz_notes, "video_store_state", None)
            video_str = tx("audit_log.unknown")
            if video:
                if video.name == "REVENUE_AVAILABLE":
                    video_str = tx("genshin_service.open_revenue_pending_collection")
                elif video.name == "CURRENTLY_OPEN":
                    video_str = tx("genshin_service.open")
                elif video.name == "WAITING_TO_OPEN":
                    video_str = tx("genshin_service.closed_waiting_to_open")

            return {
                "type": "zzz",
                "uid": uid,
                "battery": battery.current if battery else 0,
                "max_battery": battery.max if battery else 240,
                "battery_recovery": battery.seconds_till_full if battery else 0,
                "engagement": zzz_notes.engagement,
                "scratch_completed": zzz_notes.scratch_card_completed,
                "video_store": video_str,
            }
        elif game_str == "honkai":
            honkai_notes = await client.get_honkai_notes(uid)
            return {
                "type": "honkai",
                "uid": uid,
                "current_stamina": honkai_notes.current_stamina,
                "max_stamina": honkai_notes.max_stamina,
                "stamina_recovery": self._timedelta_to_seconds(
                    honkai_notes.stamina_recover_time
                ),
                "train_score": honkai_notes.current_train_score,
            }
        else:
            raise ValueError(tx("genshin_service.unsupported_game_type"))

    async def redeem_code(
        self, discord_user_id: int, game_str: str, code: str
    ) -> list[dict[Any, Any]]:
        """Redeem a gift code for every UID the user has linked in this game."""
        client = self.get_client(discord_user_id)
        user_data = self._accounts[str(discord_user_id)]

        # Keep the UIDs of the matching game
        game_accs = [
            acc
            for acc in user_data.get("game_accounts", [])
            if self.map_game_biz_to_str(acc["game_biz"]) == game_str
        ]

        if not game_accs:
            raise ValueError(
                tx("genshin_service.no_game_account_is_linked_to", v0=(game_str))
            )

        results = []
        game_enum = self._get_game_enum(game_str)

        for acc in game_accs:
            uid = acc["uid"]
            try:
                await client.redeem_code(code, uid=uid, game=game_enum)
                results.append(
                    {
                        "uid": uid,
                        "nickname": acc["nickname"],
                        "success": True,
                        "message": tx("genshin_service.code_redeemed"),
                    }
                )
            except genshin.errors.RedemptionClaimed:
                results.append(
                    {
                        "uid": uid,
                        "nickname": acc["nickname"],
                        "success": False,
                        "message": tx(
                            "genshin_service.this_code_has_already_been_redeemed"
                        ),
                    }
                )
            except genshin.errors.RedemptionCooldown:
                results.append(
                    {
                        "uid": uid,
                        "nickname": acc["nickname"],
                        "success": False,
                        "message": tx(
                            "genshin_service.redemption_requests_are_too_frequent_retry"
                        ),
                    }
                )
            except genshin.errors.RedemptionInvalid:
                results.append(
                    {
                        "uid": uid,
                        "nickname": acc["nickname"],
                        "success": False,
                        "message": tx("genshin_service.invalid_code_or_the_code_is"),
                    }
                )
            except Exception as e:
                results.append(
                    {
                        "uid": uid,
                        "nickname": acc["nickname"],
                        "success": False,
                        "message": tx("genshin_service.error", v0=(str(e))),
                    }
                )

        return results
