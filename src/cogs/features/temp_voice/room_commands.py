"""envc* commands an owner uses on their own room: name, limit, bitrate, hide and lock."""

from datetime import datetime

import discord

from src.cogs.features.temp_voice.shared import ENVC_PREFIX
from src.cogs.features.temp_voice.shared import TZ_OFFSET
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_storage


class RoomCommands:
    """What an owner changes about their own room."""

    async def _cmd_help(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        embed = discord.Embed(
            title=tx("temp_voice.help_temporary_voice_channel_commands"),
            description=(
                tx("temp_voice.these_commands_apply_to_a_temporary", v0=(ENVC_PREFIX))
            ),
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("temp_voice.basic_settings"),
            value=(
                tx(
                    "temp_voice.name_name_rename_the_channel_limit",
                    v0=(ENVC_PREFIX),
                    v1=(ENVC_PREFIX),
                    v2=(ENVC_PREFIX),
                )
            ),
            inline=False,
        )
        embed.add_field(
            name=tx("temp_voice.privacy_settings"),
            value=(
                tx(
                    "temp_voice.hide_hide_the_channel_unhide_make",
                    v0=(ENVC_PREFIX),
                    v1=(ENVC_PREFIX),
                    v2=(ENVC_PREFIX),
                    v3=(ENVC_PREFIX),
                )
            ),
            inline=False,
        )
        embed.add_field(
            name=tx("temp_voice.participant_management"),
            value=(
                tx(
                    "temp_voice.kick_member_disconnect_a_member_ban",
                    v0=(ENVC_PREFIX),
                    v1=(ENVC_PREFIX),
                    v2=(ENVC_PREFIX),
                )
            ),
            inline=False,
        )
        embed.add_field(
            name=tx("temp_voice.ownership_management"),
            value=(
                tx(
                    "temp_voice.transfer_member_transfer_ownership_to_a",
                    v0=(ENVC_PREFIX),
                    v1=(ENVC_PREFIX),
                )
            ),
            inline=False,
        )
        embed.set_footer(
            text=tx(
                "temp_voice.server_commands_apply_to_the_current",
                v0=(message.guild.name),
            )
        )
        await message.reply(embed=embed, mention_author=False)

    async def _cmd_name(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        if not args:
            await message.reply(
                tx("temp_voice.failed_provide_a_new_name_for", v0=(ENVC_PREFIX)),
                mention_author=False,
            )
            return
        if len(args) > 100:
            await message.reply(
                tx("temp_voice.failed_the_channel_name_must_not"), mention_author=False
            )
            return

        try:
            await channel.edit(name=args)
            await message.reply(
                tx("temp_voice.success_channel_renamed_to", v0=(args)),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_lacks_permission_to"),
                mention_author=False,
            )
        except discord.HTTPException as e:
            await message.reply(
                tx("temp_voice.failed_update_failed_discord_error", v0=(e)),
                mention_author=False,
            )

    async def _cmd_limit(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        if not args.isdigit():
            await message.reply(
                tx("temp_voice.failed_enter_a_valid_number_for", v0=(ENVC_PREFIX)),
                mention_author=False,
            )
            return
        limit = int(args)
        if limit < 0 or limit > 99:
            await message.reply(
                tx("temp_voice.failed_the_member_limit_must_be"), mention_author=False
            )
            return

        try:
            await channel.edit(user_limit=limit)
            limit_text = (
                tx("anti_spam.members", v0=(limit))
                if limit > 0
                else tx("audit_log.unlimited")
            )
            await message.reply(
                tx("temp_voice.success_channel_member_limit", v0=(limit_text)),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_lacks_permission_to"),
                mention_author=False,
            )
        except discord.HTTPException as e:
            await message.reply(
                tx("temp_voice.failed_update_failed_discord_error", v0=(e)),
                mention_author=False,
            )

    async def _cmd_bitrate(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        if not args.isdigit():
            await message.reply(
                tx(
                    "temp_voice.failed_enter_a_valid_number_for_29f742",
                    v0=(ENVC_PREFIX),
                ),
                mention_author=False,
            )
            return
        bitrate = int(args)

        # The limit depends on the server's boost level
        max_bitrate = message.guild.bitrate_limit // 1000
        if bitrate < 8 or bitrate > max_bitrate:
            await message.reply(
                tx("temp_voice.failed_bitrate_must_be_between_8", v0=(max_bitrate)),
                mention_author=False,
            )
            return

        try:
            await channel.edit(bitrate=bitrate * 1000)
            await message.reply(
                tx("temp_voice.success_channel_bitrate_kbps", v0=(bitrate)),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_lacks_permission_to"),
                mention_author=False,
            )
        except discord.HTTPException as e:
            await message.reply(
                tx("temp_voice.failed_update_failed_discord_error", v0=(e)),
                mention_author=False,
            )

    async def _cmd_hide(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        try:
            await channel.set_permissions(
                message.guild.default_role, view_channel=False
            )
            await message.reply(
                tx("temp_voice.success_channel_hidden_from_other_members"),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_unhide(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        try:
            await channel.set_permissions(message.guild.default_role, view_channel=True)
            await message.reply(
                tx("temp_voice.success_channel_is_visible"), mention_author=False
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_lock(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        try:
            await channel.set_permissions(message.guild.default_role, connect=False)
            await message.reply(
                tx("temp_voice.success_channel_locked_only_invited_members"),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_unlock(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_owned_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary"),
                mention_author=False,
            )
            return
        channel, _ = result

        try:
            await channel.set_permissions(message.guild.default_role, connect=True)
            await message.reply(
                tx("temp_voice.success_channel_unlocked_anyone_can_join"),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )
