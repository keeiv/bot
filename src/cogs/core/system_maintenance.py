import asyncio
import gc
import logging

from discord.ext import commands
from discord.ext import tasks
import psutil  # type: ignore[import-untyped]  # upstream package has no typing metadata

from src.utils.database_manager import get_database_manager

log = logging.getLogger(__name__)


class SystemMaintenance(commands.Cog):
    """Background system maintenance."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.memory_threshold = 80.0
        # Share of the host's memory held by this process; only this is
        # something the bot itself can do anything about.
        self.process_memory_threshold = 25.0
        self.cpu_threshold = 80.0
        self._memory_pressure = False

        self._maintenance_task.start()

    async def cog_unload(self) -> None:
        self._maintenance_task.cancel()

    @tasks.loop(minutes=30)
    async def _maintenance_task(self) -> None:
        await self.bot.wait_until_ready()

        try:
            await self.perform_system_cleanup()
            await self.check_system_health()
        except Exception:
            log.exception("[系統維護] 定期任務錯誤")

    async def perform_system_cleanup(self) -> None:
        gc.collect()
        await self.cleanup_old_data()

    async def cleanup_old_data(self) -> None:
        """Clear only caches that have a TTL; real records are kept."""
        manager = get_database_manager()
        if manager is not None:
            await manager.cleanup_expired_cache()

    async def check_system_health(self) -> None:
        try:
            memory_percent = psutil.virtual_memory().percent
            cpu_percent = await asyncio.to_thread(psutil.cpu_percent, 1)

            process = psutil.Process()
            own_percent = process.memory_percent()
            pressure = memory_percent > self.memory_threshold
            # Said when it starts, not on every round while it lasts.
            if pressure and not self._memory_pressure:
                log.warning(
                    "[診斷] 記憶體使用率過高: %.1f%%（本程序 %.0f MB，%.1f%%）",
                    memory_percent,
                    process.memory_info().rss / 1048576,
                    own_percent,
                )
            self._memory_pressure = pressure

            if own_percent > self.process_memory_threshold:
                log.warning("[診斷] 本程序記憶體使用過高: %.1f%%", own_percent)
                await self.perform_emergency_cleanup()

            if cpu_percent > self.cpu_threshold:
                log.warning("[診斷] CPU 使用率過高: %.1f%%", cpu_percent)

        except Exception:
            log.exception("[診斷] 健康檢查錯誤")

    async def perform_emergency_cleanup(self) -> None:
        gc.collect()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SystemMaintenance(bot))
