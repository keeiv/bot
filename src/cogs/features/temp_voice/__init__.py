"""Temporary voice channels: the cog, its listeners and the envc* dispatcher."""

from typing import Any, Optional, TYPE_CHECKING

import discord
from discord.ext import commands

from src.cogs.features.temp_voice.admin_commands import AdminCommands
from src.cogs.features.temp_voice.groups import temp_voice
from src.cogs.features.temp_voice.member_commands import MemberCommands
from src.cogs.features.temp_voice.room_commands import RoomCommands
from src.cogs.features.temp_voice.shared import _service
from src.cogs.features.temp_voice.shared import ENVC_PREFIX
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

if TYPE_CHECKING:
    from src.bot import Bot


class TempVoice(
    AdminCommands,
    RoomCommands,
    MemberCommands,
    commands.Cog,
):
    """Temporary voice channels."""

    # The parts add their commands to these groups.
    temp_voice = temp_voice

    def __init__(self, bot: "Bot") -> None:
        self.bot = bot
        self.service = _service

    # ── Administrator slash commands ──────────────────────────────────

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Clear leftover temporary channel records at startup."""
        all_ids = await run_storage(self.service.get_all_channel_ids)
        if not all_ids:
            return

        valid_ids: set[int] = set()
        for channel_id in all_ids:
            ch = self.bot.get_channel(channel_id)
            if ch is not None:
                valid_ids.add(channel_id)

        removed = await run_storage(self.service.remove_stale_channels, valid_ids)
        if removed:
            print(f"[TempVoice] 啟動清理：已移除 {removed} 筆殘留頻道記錄")

    @commands.Cog.listener()
    @localized("member")
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        """Watch voice states: create on trigger, delete channels found empty."""
        guild = member.guild
        config = await run_storage(self.service.get_guild_config, guild.id)

        # ── A member joined the trigger channel: create a temporary channel ───
        if (
            config
            and after.channel
            and after.channel.id == config["trigger_channel_id"]
        ):
            await self._create_temp_channel(member, guild, config)

        # ── A member left a channel: delete it if it is empty ─────────────
        if before.channel and before.channel.id != (
            config["trigger_channel_id"] if config else None
        ):
            ch_data = await run_storage(self.service.get_channel, before.channel.id)
            if ch_data and len(before.channel.members) == 0:
                await run_storage(self.service.remove_channel, before.channel.id)
                try:
                    await before.channel.delete(
                        reason=tx(
                            "temp_voice.empty_temporary_voice_channel_deleted_automatically"
                        )
                    )
                except discord.HTTPException:
                    pass

    async def _create_temp_channel(
        self,
        member: discord.Member,
        guild: discord.Guild,
        config: dict[Any, Any],
    ) -> None:
        """Create a temporary voice channel and move the member into it."""
        template = config.get("name_template", tx("temp_voice.s_room"))
        channel_name = template.replace("{username}", member.display_name)

        category_id = config.get("category_id")
        category = guild.get_channel(category_id) if category_id else None

        try:
            new_channel = await guild.create_voice_channel(
                name=channel_name,
                category=(
                    category if isinstance(category, discord.CategoryChannel) else None
                ),
                reason=tx(
                    "temp_voice.temporary_voice_channel_created",
                    v0=(member),
                    v1=(member.id),
                ),
            )
            # Give the creator permission to manage the channel
            await new_channel.set_permissions(
                member,
                manage_channels=True,
                move_members=True,
                connect=True,
                view_channel=True,
            )
            await run_storage(
                self.service.save_channel,
                channel_id=new_channel.id,
                guild_id=guild.id,
                owner_id=member.id,
            )
            await member.move_to(
                new_channel, reason=tx("temp_voice.moved_to_temporary_voice_channel")
            )
        except discord.Forbidden:
            pass
        except discord.HTTPException:
            pass

    # ── Handling of the envc* prefix commands ─────────────────────────

    @commands.Cog.listener()
    @localized("message")
    async def on_message(self, message: discord.Message) -> None:
        """Handle the envc* prefix commands."""
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        if message.author.bot:
            return
        if not message.guild:
            return
        if not message.content.startswith(ENVC_PREFIX):
            return

        if await self.bot.blacklist_manager.check(message.author.id):
            return

        content = message.content[len(ENVC_PREFIX) :].strip()
        parts = content.split(maxsplit=1)
        if not parts:
            return

        cmd = parts[0].lower()
        args = parts[1].strip() if len(parts) > 1 else ""

        handlers = {
            "help": self._cmd_help,
            "name": self._cmd_name,
            "limit": self._cmd_limit,
            "bitrate": self._cmd_bitrate,
            "hide": self._cmd_hide,
            "unhide": self._cmd_unhide,
            "lock": self._cmd_lock,
            "unlock": self._cmd_unlock,
            "kick": self._cmd_kick,
            "ban": self._cmd_ban,
            "unban": self._cmd_unban,
            "transfer": self._cmd_transfer,
            "claim": self._cmd_claim,
        }

        handler = handlers.get(cmd)
        if handler:
            await handler(message, args)
        else:
            await message.reply(
                tx(
                    "temp_voice.failed_unknown_command_use_help_to",
                    v0=(ENVC_PREFIX),
                    v1=(cmd),
                    v2=(ENVC_PREFIX),
                ),
                mention_author=False,
            )

    # ── Helpers ───────────────────────────────────────────────────────

    def _get_user_owned_channel(
        self, member: discord.Member
    ) -> Optional[tuple[discord.VoiceChannel, dict[Any, Any]]]:
        """The temporary voice channel the user is in and owns."""
        voice = member.voice
        if not voice or not voice.channel:
            return None
        ch_data = self.service.get_channel(voice.channel.id)
        if not ch_data:
            return None
        if ch_data["owner_id"] != member.id:
            return None
        return voice.channel, ch_data  # type: ignore[return-value]

    def _get_user_in_temp_channel(
        self, member: discord.Member
    ) -> Optional[tuple[discord.VoiceChannel, dict[Any, Any]]]:
        """The temporary voice channel the user is in (whoever owns it)."""
        voice = member.voice
        if not voice or not voice.channel:
            return None
        ch_data = self.service.get_channel(voice.channel.id)
        if not ch_data:
            return None
        return voice.channel, ch_data  # type: ignore[return-value]

    # ── Command implementations ───────────────────────────────────────


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TempVoice(bot))
