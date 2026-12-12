"""HoYoLAB / Miyoushe: the cog, its character cache and the daily check-in round."""

import asyncio
from datetime import datetime
import logging

import discord
from discord.ext import commands
from discord.ext import tasks
import genshin

from src.cogs.features.genshin_cog.account_commands import AccountCommands
from src.cogs.features.genshin_cog.constants import TZ_OFFSET
from src.cogs.features.genshin_cog.groups import mhy_group
from src.cogs.features.genshin_cog.notes_commands import NotesCommands
from src.cogs.features.genshin_cog.record_commands import RecordCommands
from src.services.genshin_service import GenshinService
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

log = logging.getLogger(__name__)


class GenshinCog(
    AccountCommands,
    NotesCommands,
    RecordCommands,
    commands.Cog,
):
    """HoYoLAB / Miyoushe automation and lookups."""

    # The parts add their commands to these groups.
    mhy_group = mhy_group

    def __init__(self, bot: commands.Bot) -> None:
        """Set up GenshinCog."""
        self.bot = bot
        self.service = GenshinService()

        # Start the automatic check-in task
        self._auto_signin_loop.start()
        # Load the character database cache asynchronously
        self._character_task = asyncio.create_task(self._init_character_names())

    async def cog_unload(self) -> None:
        """Cancel the background tasks when the cog unloads."""
        self._auto_signin_loop.cancel()
        self._character_task.cancel()
        await asyncio.gather(self._character_task, return_exceptions=True)

    async def _init_character_names(self) -> None:
        """Fill the character database cache."""
        try:
            print("[Genshin Cog] 正在下載與更新角色資料庫快取...")
            await genshin.utility.update_characters_any(
                langs=["zh-cn", "zh-tw", "en-us"]
            )
            print("[Genshin Cog] 角色資料庫快取更新完成！")
        except Exception as e:
            print(f"[Genshin Cog] 角色資料庫快取更新失敗: {e}")

    def _get_game_display_name(self, game_str: str) -> str:
        """The display name of a game."""
        mapping = {
            "genshin": tx("genshin_cog.genshin_impact"),
            "starrail": tx("genshin_cog.honkai_star_rail"),
            "zzz": tx("genshin_cog.zenless_zone_zero"),
            "honkai": tx("genshin_cog.honkai_impact_3rd"),
            "tot": tx("genshin_cog.tears_of_themis"),
        }
        return mapping.get(game_str.lower(), "HoYoLAB")

    def _format_seconds(self, seconds: int) -> str:
        """Format seconds as a readable time."""
        if seconds <= 0:
            return tx("genshin_cog.full")
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        if hours > 0:
            return tx("genshin_cog.about_hours_minutes", v0=(hours), v1=(minutes))
        return tx("genshin_cog.about_minutes", v0=(minutes))

    # ── Background check-in task ──────────────────────────────────────

    @tasks.loop(minutes=30)
    async def _auto_signin_loop(self) -> None:
        # A round that raises would stop the loop until the next restart.
        try:
            await self._auto_signin_round()
        except Exception:
            log.exception("Daily check-in round failed; trying again next round")

    async def _auto_signin_round(self) -> None:
        now = datetime.now(TZ_OFFSET)
        # Check in automatically after 8:00 in the morning
        # Runs if today's has not run yet and it is past 8:00 AM
        if now.hour < 8:
            return
        today_str = now.strftime("%Y-%m-%d")
        if getattr(self, "_signin_done_day", "") == today_str:
            return
        if await run_storage(self.service.get_last_signin_date) == today_str:
            self._signin_done_day = today_str
            return
        print(f"[Genshin Cog] 啟動 {today_str} 自動每日簽到...")
        results = await self.service.run_global_auto_sign_in()
        # The day counts as done only once everyone was tried: a run cut short
        # by a restart starts over (a repeated check-in answers "already done").
        # Remembered here as well, so a date that cannot be stored does not
        # send the reports again half an hour later.
        self._signin_done_day = today_str
        try:
            await run_storage(self.service.save_last_signin_date, today_str)
        except Exception:
            log.exception("Could not store the check-in date")

        # Tell the user by DM
        for user_id, user_results in results.items():
            await self._send_signin_report(user_id, user_results)

    @localized("user_id")
    async def _send_signin_report(self, user_id: int, user_results: list) -> None:
        try:
            user = self.bot.get_user(user_id)
            if user is None:
                user = await self.bot.fetch_user(user_id)
            if user:
                embed = discord.Embed(
                    title=tx("genshin_cog.hoyolab_miyoushe_automatic_daily_check_in"),
                    color=discord.Color.from_rgb(46, 204, 113),
                    timestamp=datetime.now(TZ_OFFSET),
                )
                lines = []
                for res in user_results:
                    game_name = self._get_game_display_name(res["game"])
                    status_emoji = "" if res["success"] else ""
                    lines.append(
                        f"{status_emoji} **{game_name}** ({res['nickname']}): {res['message']}"
                    )
                embed.description = "\n".join(lines)
                embed.set_footer(
                    text=tx("genshin_cog.use_mhy_toggle_autosignin_to_disable")
                )
                await user.send(embed=embed)
        except Exception as e:
            print(f"[Genshin Cog] 無法發送通知給使用者 {user_id}: {e}")

    @_auto_signin_loop.before_loop
    async def _before_auto_signin(self) -> None:
        try:
            await self.bot.wait_until_ready()
        except RuntimeError:
            self._auto_signin_loop.cancel()

    # ── Slash commands ────────────────────────────────────────────────


async def setup(bot: commands.Bot) -> None:
    """Load the cog."""
    await bot.add_cog(GenshinCog(bot))
