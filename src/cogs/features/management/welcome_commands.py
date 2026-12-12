"""/welcome: the message new members are greeted with."""

import discord
from discord import app_commands

from src.cogs.features.management.groups import welcome
from src.services.management_service import MAX_WELCOME
from src.services.management_service import MAX_WELCOME_EMBED
from src.services.management_service import render_welcome
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class WelcomeCommands:
    """The welcome message."""

    @welcome.command(name="setup", description="Set up the welcome message")
    @app_commands.describe(
        channel="The channel for welcome messages",
        message="The welcome message",
        embed_title="Embed title",
        embed_color="Embed colour (hex)",
        auto_role="Role to give new members",
        send_dm="Also send it as a DM",
    )
    @localized("interaction")
    async def welcome_setup(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        message: str | None = None,
        embed_title: str | None = None,
        embed_color: str | None = None,
        auto_role: discord.Role | None = None,
        send_dm: bool = False,
    ) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.response.send_message(
                tx("management.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        guild_id = str(interaction.guild.id)

        welcome_config = {
            "channel_id": channel.id,
            "message": message or tx("management.welcome_to"),
            "send_dm": send_dm,
        }

        if embed_title:
            welcome_config["embed_title"] = embed_title

        if embed_color:
            try:
                welcome_config["embed_color"] = int(embed_color.lstrip("#"), 16)
            except ValueError:
                await interaction.followup.send(
                    tx("management.failed_invalid_color_use_a_hexadecimal"),
                    ephemeral=True,
                )
                return

        if auto_role:
            if auto_role.is_default():
                await interaction.followup.send(
                    tx("management.failed_the_everyone_role_cannot_be_9e2c5a"),
                    ephemeral=True,
                )
                return
            welcome_config["auto_role_id"] = auto_role.id

        await run_storage(self.service.set_welcome_config, guild_id, welcome_config)

        response_msg = tx(
            "management.success_welcome_messages_will_be_sent", v0=(channel.mention)
        )
        if auto_role:
            response_msg += tx("management.automatic_role", v0=(auto_role.mention))
        if send_dm:
            response_msg += tx("management.dm_notifications_enabled")

        await interaction.followup.send(response_msg)

    @welcome.command(name="templates", description="Show welcome message templates")
    @localized("interaction")
    async def welcome_templates(self, interaction: discord.Interaction) -> None:
        templates = [
            {
                "name": tx("management.basic"),
                "message": tx("management.welcome_to_there_are_now_members"),
            },
            {
                "name": tx("management.friendly"),
                "message": tx("management.hello_welcome_to_introductions_are_welcome"),
            },
            {
                "name": tx("management.formal"),
                "message": tx("management.welcome_to_please_read_the_rules"),
            },
            {
                "name": tx("management.gaming"),
                "message": tx("management.joined_the_game_welcome_to_ready"),
            },
            {
                "name": tx("management.community"),
                "message": tx("management.welcome_to_the_community_member_number"),
            },
        ]

        embed = discord.Embed(
            title=tx("management.welcome_messages_default_templates"),
            description=tx("management.available_variables"),
            color=discord.Color.from_rgb(52, 152, 219),
        )

        for template in templates:
            embed.add_field(
                name=template["name"], value=template["message"], inline=False
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @welcome.command(name="preview", description="Preview the welcome message")
    @app_commands.describe(
        test_user="Sample user name", test_server="Sample server name"
    )
    @localized("interaction")
    async def welcome_preview(
        self,
        interaction: discord.Interaction,
        test_user: str | None = None,
        test_server: str | None = None,
    ) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        guild_id = str(interaction.guild.id)

        welcome_config = self.service.get_welcome_config(guild_id)
        if not welcome_config:
            await interaction.response.send_message(
                tx("management.failed_welcome_messages_are_not_configured"),
                ephemeral=True,
            )
            return

        user_mention = test_user or interaction.user.mention
        server_name = test_server or interaction.guild.name

        message = render_welcome(
            welcome_config["message"],
            MAX_WELCOME_EMBED,
            user=user_mention,
            username=interaction.user.display_name,
            server=server_name,
            count=interaction.guild.member_count,
            created_at=interaction.guild.created_at.strftime("%Y/%m/%d"),
        )

        if "embed_title" in welcome_config or "embed_color" in welcome_config:
            embed = discord.Embed(
                title=welcome_config.get("embed_title"),
                description=message,
                color=welcome_config.get(
                    "embed_color", discord.Color.from_rgb(52, 152, 219)
                ),
            )
            embed.set_thumbnail(
                url=interaction.guild.icon.url if interaction.guild.icon else None
            )
            embed.set_footer(
                text=tx("management.member_number", v0=(interaction.guild.member_count))
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(
                tx("management.preview", v0=(message[: MAX_WELCOME - 10])),
                ephemeral=True,
            )

    @welcome.command(name="disable", description="Turn off welcome messages")
    @localized("interaction")
    async def welcome_disable(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(thinking=True, ephemeral=False)
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.followup.send(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.followup.send(
                tx("management.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        guild_id = str(interaction.guild.id)

        if await run_storage(self.service.clear_welcome_config, guild_id):
            await interaction.followup.send(
                tx("management.success_welcome_messages_disabled")
            )
        else:
            await interaction.followup.send(
                tx("management.failed_welcome_messages_are_not_enabled"), ephemeral=True
            )
