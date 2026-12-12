"""The daily check-in, for one member and for everyone who asked for it."""

import asyncio
from typing import Any

import genshin

from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class SignIn:
    """Daily check-in."""

    async def claim_daily_signin_for_user(
        self, discord_user_id: int
    ) -> list[dict[Any, Any]]:
        """Check in every game account one user owns, by hand or on schedule."""
        client = self.get_client(discord_user_id)
        user_data = self._accounts[str(discord_user_id)]
        results = []

        completed_games = set()

        for acc in user_data.get("game_accounts", []):
            game_str = self.map_game_biz_to_str(acc["game_biz"])
            if game_str == "unknown" or game_str in completed_games:
                continue

            game_enum = self._get_game_enum(game_str)
            try:
                reward = await client.claim_daily_reward(game=game_enum)
                results.append(
                    {
                        "game": game_str,
                        "nickname": acc["nickname"],
                        "success": True,
                        "message": (
                            tx(
                                "genshin_service.check_in_successful_reward",
                                v0=(reward.name),
                                v1=(reward.amount),
                            )
                            if reward
                            else tx("genshin_service.check_in_successful")
                        ),
                    }
                )
            except genshin.errors.AlreadyClaimed:
                results.append(
                    {
                        "game": game_str,
                        "nickname": acc["nickname"],
                        "success": True,
                        "message": tx("genshin_service.already_checked_in_today"),
                    }
                )
            except Exception as e:
                results.append(
                    {
                        "game": game_str,
                        "nickname": acc["nickname"],
                        "success": False,
                        "message": tx("genshin_service.check_in_failed", v0=(str(e))),
                    }
                )
            completed_games.add(game_str)

        return results

    async def run_global_auto_sign_in(self) -> dict[int, list[dict[Any, Any]]]:
        """Scheduled background task: check in every user who has automatic check-in on."""
        results = {}
        for user_id, info in self._accounts.items():
            if not info.get("auto_sign_in", True):
                continue
            results[int(user_id)] = await self._background_sign_in(int(user_id))
            await asyncio.sleep(10)
        return results

    @localized("user_id")
    async def _background_sign_in(self, user_id: int) -> list[dict[Any, Any]]:
        try:
            user_results = await self.claim_daily_signin_for_user(int(user_id))
            return user_results
        except Exception as e:
            return [
                {
                    "game": "all",
                    "nickname": "N/A",
                    "success": False,
                    "message": tx("genshin_service.initialization_failed", v0=(str(e))),
                }
            ]

    # ── Helpers ───────────────────────────────────────────────────────
