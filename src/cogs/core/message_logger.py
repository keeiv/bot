"""Log of edited and deleted messages."""

from datetime import timedelta
from datetime import timezone

import discord
from discord.ext import commands
from discord.ext import tasks

from src.cogs.features.achievements import Achievements
from src.services.config_manager import ensure_data_dir
from src.services.message_log_service import MessageLogService
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

TZ_OFFSET = timezone(timedelta(hours=8))


class MessageLogger(commands.Cog):
    """Log of edited and deleted messages."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.service = MessageLogService()
        ensure_data_dir()
        self._cleanup_task.start()

    async def logging(self, guild_id: int) -> bool:
        """Whether this server set a log channel; others' messages are never kept."""
        return bool(await run_storage(self.service.get_log_channel_id, guild_id))

    async def cog_unload(self) -> None:
        self._cleanup_task.cancel()

    @tasks.loop(hours=24)
    async def _cleanup_task(self) -> None:
        """Regularly remove message logs older than the retention period."""
        await self.bot.wait_until_ready()
        try:
            removed = await run_storage(self.service.cleanup_old_logs)
            if removed:
                print(f"[清理] 已移除 {removed} 筆舊訊息日誌")
        except Exception as e:
            print(f"[清理] 日誌清理失敗: {e}")

    # ── Listeners ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    @localized("message")
    async def on_message(self, message: discord.Message) -> None:
        """Keep a message's content for the edit and delete log (only in servers with a log channel)."""
        if message.author.bot or message.guild is None:
            return
        if not await self.logging(message.guild.id):
            return
        if not (
            await run_storage(self.service.get_record, message.guild.id, message.id)
        ):
            await run_storage(
                self.service.add_record,
                message.guild.id,
                message.id,
                message.content,
                message.author.id,
                message.channel.id,
                message.attachments or None,
            )

    @commands.Cog.listener()
    @localized("before")
    async def on_message_edit(
        self, before: discord.Message, after: discord.Message
    ) -> None:
        """Listen for message edits."""
        if before.guild is None or before.author.bot:
            return
        if not await self.logging(before.guild.id):
            return
        before_attachment_urls = [a.url for a in before.attachments]
        after_attachment_urls = [a.url for a in after.attachments]
        if (
            before.content == after.content
            and before_attachment_urls == after_attachment_urls
        ):
            return
        try:
            guild_id = before.guild.id
            channel_id = before.channel.id
            message_id = before.id
            user_id = before.author.id
            user_name = str(before.author)

            record = await run_storage(self.service.get_record, guild_id, message_id)
            if not record:
                await run_storage(
                    self.service.add_record,
                    guild_id,
                    message_id,
                    before.content,
                    user_id,
                    channel_id,
                    before.attachments or None,
                )
                edit_count = 1
            else:
                edit_count = 1 + len(record.get("edit_history", []))

            await run_storage(
                self.service.record_edit, guild_id, message_id, after.content
            )

            log_channel_id = await run_storage(
                self.service.get_log_channel_id, guild_id
            )
            if not log_channel_id:
                return

            log_channel = self.bot.get_channel(log_channel_id)
            if log_channel is None:
                log_channel = await self.bot.fetch_channel(log_channel_id)
            if not isinstance(log_channel, discord.TextChannel):
                return

            embed = self.service.build_edit_embed(
                guild_id=guild_id,
                channel_id=channel_id,
                message_id=message_id,
                user_id=user_id,
                user_name=user_name,
                guild_name=before.guild.name,
                before_content=before.content,
                after_content=after.content,
                edit_count=edit_count,
                before_attachments=before_attachment_urls,
                after_attachments=after_attachment_urls,
            )
            await log_channel.send(embed=embed)

            try:
                achievements_cog = self.bot.get_cog("Achievements")
                if isinstance(achievements_cog, Achievements):
                    await run_storage(
                        achievements_cog.trigger_edit_achievement, user_id, guild_id
                    )
            except Exception as e:
                print(f"[成就] 編輯成就觸發失敗: {e}")

        except Exception as e:
            print(f"[失敗] 編輯監聽出錯: {e}")

    @commands.Cog.listener()
    @localized("message")
    async def on_message_delete(self, message: discord.Message) -> None:
        """Listen for message deletions."""
        if message.guild is None or message.author.bot:
            return
        if not await self.logging(message.guild.id):
            return
        try:
            guild_id = message.guild.id
            channel_id = message.channel.id
            message_id = message.id
            user_id = message.author.id
            user_name = str(message.author)

            record = await run_storage(self.service.get_record, guild_id, message_id)
            if not record:
                await run_storage(
                    self.service.add_record,
                    guild_id,
                    message_id,
                    message.content,
                    user_id,
                    channel_id,
                    message.attachments or None,
                )

            await run_storage(self.service.mark_deleted, guild_id, message_id)

            log_channel_id = await run_storage(
                self.service.get_log_channel_id, guild_id
            )
            if not log_channel_id:
                return

            log_channel = self.bot.get_channel(log_channel_id)
            if log_channel is None:
                log_channel = await self.bot.fetch_channel(log_channel_id)
            if not isinstance(log_channel, discord.TextChannel):
                return

            embed = self.service.build_delete_embed(
                guild_id=guild_id,
                channel_id=channel_id,
                message_id=message_id,
                user_id=user_id,
                user_name=user_name,
                guild_name=message.guild.name,
                content=message.content,
                attachments=[a.url for a in message.attachments],
            )
            await log_channel.send(embed=embed)

            try:
                achievements_cog = self.bot.get_cog("Achievements")
                if isinstance(achievements_cog, Achievements):
                    await run_storage(
                        achievements_cog.trigger_delete_achievement,
                        user_id,
                        guild_id,
                    )
            except Exception as e:
                print(f"[成就] 刪除成就觸發失敗: {e}")

        except Exception as e:
            print(f"[失敗] 刪除監聽出錯: {e}")

    # ── Commands ──────────────────────────────────────────────────────

    @discord.app_commands.command(
        name="message_log_settings",
        description="Set the channel that logs edited and deleted messages",
    )
    @discord.app_commands.describe(channel="The channel for the log")
    @discord.app_commands.default_permissions(administrator=True)
    @localized("interaction")
    async def set_log_channel(
        self, interaction: discord.Interaction, channel: discord.TextChannel
    ) -> None:
        """Set the log channel."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                tx("message_logger.failed_administrator_permission_is_required_for"),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.service.set_log_channel_id, interaction.guild_id, channel.id
        )
        embed = discord.Embed(
            title=tx("message_logger.success_settings_saved"),
            description=tx(
                "message_logger.message_edit_and_deletion_logs_will",
                v0=(channel.mention),
            ),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    """Load the cog."""
    await bot.add_cog(MessageLogger(bot))
