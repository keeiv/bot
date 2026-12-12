"""envc* commands about other members: kick, ban, unban, transfer and claim."""

import discord

from src.cogs.features.temp_voice.shared import ENVC_PREFIX
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_storage


class MemberCommands:
    """What an owner does about other members, and who owns the room."""

    async def _cmd_kick(self, message: discord.Message, args: str) -> None:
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

        if not message.mentions:
            await message.reply(
                tx(
                    "temp_voice.failed_mention_the_member_to_disconnect",
                    v0=(ENVC_PREFIX),
                ),
                mention_author=False,
            )
            return

        target = message.mentions[0]
        if not isinstance(target, discord.Member):
            await message.reply(
                tx("temp_voice.specify_a_member_of_this_server"), mention_author=False
            )
            return
        if target.id == message.author.id:
            await message.reply(
                tx("temp_voice.failed_self_kicking_is_not_allowed"),
                mention_author=False,
            )
            return

        if (
            target.voice
            and target.voice.channel
            and target.voice.channel.id == channel.id
        ):
            try:
                await target.move_to(
                    None,
                    reason=tx(
                        "temp_voice.temporary_voice_channel_kick_by",
                        v0=(message.author),
                        v1=(message.author.id),
                    ),
                )
                await message.reply(
                    tx(
                        "temp_voice.success_disconnected_from_the_channel",
                        v0=(target.mention),
                    ),
                    mention_author=False,
                )
            except discord.Forbidden:
                await message.reply(
                    tx("temp_voice.failed_the_bot_lacks_the_move"), mention_author=False
                )
        else:
            await message.reply(
                tx("temp_voice.failed_is_not_in_this_channel", v0=(target.mention)),
                mention_author=False,
            )

    async def _cmd_ban(self, message: discord.Message, args: str) -> None:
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

        if not message.mentions:
            await message.reply(
                tx("temp_voice.failed_mention_the_member_to_block", v0=(ENVC_PREFIX)),
                mention_author=False,
            )
            return

        target = message.mentions[0]
        if not isinstance(target, discord.Member):
            await message.reply(
                tx("temp_voice.specify_a_member_of_this_server"), mention_author=False
            )
            return
        if target.id == message.author.id:
            await message.reply(
                tx("temp_voice.failed_self_blocking_is_not_allowed"),
                mention_author=False,
            )
            return

        await run_storage(self.service.add_ban, channel.id, target.id)
        try:
            await channel.set_permissions(target, connect=False, view_channel=False)
            # If the target is in the channel, remove them as well
            if (
                target.voice
                and target.voice.channel
                and target.voice.channel.id == channel.id
            ):
                await target.move_to(
                    None,
                    reason=tx(
                        "temp_voice.temporary_voice_channel_block_by",
                        v0=(message.author),
                        v1=(message.author.id),
                    ),
                )
            await message.reply(
                tx(
                    "temp_voice.success_is_blocked_from_this_channel",
                    v0=(target.mention),
                ),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_unban(self, message: discord.Message, args: str) -> None:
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

        if not message.mentions:
            await message.reply(
                tx("temp_voice.failed_mention_the_member_to_unblock", v0=(ENVC_PREFIX)),
                mention_author=False,
            )
            return

        target = message.mentions[0]
        if not isinstance(target, discord.Member):
            await message.reply(
                tx("temp_voice.specify_a_member_of_this_server"), mention_author=False
            )
            return
        await run_storage(self.service.remove_ban, channel.id, target.id)
        try:
            await channel.set_permissions(target, overwrite=None)
            await message.reply(
                tx(
                    "temp_voice.success_unblocked_and_able_to_join", v0=(target.mention)
                ),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_transfer(self, message: discord.Message, args: str) -> None:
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

        if not message.mentions:
            await message.reply(
                tx("temp_voice.failed_mention_the_new_owner_for", v0=(ENVC_PREFIX)),
                mention_author=False,
            )
            return

        target = message.mentions[0]
        if not isinstance(target, discord.Member):
            await message.reply(
                tx("temp_voice.specify_a_member_of_this_server"), mention_author=False
            )
            return
        if target.id == message.author.id:
            await message.reply(
                tx("temp_voice.failed_this_account_already_owns_the"),
                mention_author=False,
            )
            return

        if not (
            target.voice
            and target.voice.channel
            and target.voice.channel.id == channel.id
        ):
            await message.reply(
                tx("temp_voice.failed_must_be_in_this_channel", v0=(target.mention)),
                mention_author=False,
            )
            return

        await run_storage(self.service.set_owner, channel.id, target.id)
        try:
            # Remove the old owner's extra permissions
            await channel.set_permissions(message.author, overwrite=None)
            # Give the new owner manager permissions
            await channel.set_permissions(
                target,
                manage_channels=True,
                move_members=True,
                connect=True,
                view_channel=True,
            )
            await message.reply(
                tx(
                    "temp_voice.success_channel_ownership_transferred_to",
                    v0=(target.mention),
                ),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )

    async def _cmd_claim(self, message: discord.Message, args: str) -> None:
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        result = await run_storage(self._get_user_in_temp_channel, message.author)
        if not result:
            await message.reply(
                tx("temp_voice.failed_this_command_requires_a_temporary_ea06f2"),
                mention_author=False,
            )
            return
        channel, ch_data = result

        current_owner_id = ch_data["owner_id"]
        if current_owner_id == message.author.id:
            await message.reply(
                tx("temp_voice.info_this_account_already_owns_the"),
                mention_author=False,
            )
            return

        # Make sure the original owner is no longer in the channel
        owner_in_channel = any(m.id == current_owner_id for m in channel.members)
        if owner_in_channel:
            await message.reply(
                tx("temp_voice.failed_the_original_owner_is_still"),
                mention_author=False,
            )
            return

        await run_storage(self.service.set_owner, channel.id, message.author.id)
        try:
            await channel.set_permissions(
                message.author,
                manage_channels=True,
                move_members=True,
                connect=True,
                view_channel=True,
            )
            await message.reply(
                tx("temp_voice.success_temporary_voice_channel_ownership_claimed"),
                mention_author=False,
            )
        except discord.Forbidden:
            await message.reply(
                tx("temp_voice.failed_the_bot_cannot_change_channel"),
                mention_author=False,
            )
