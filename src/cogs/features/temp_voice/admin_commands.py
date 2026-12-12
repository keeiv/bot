"""/temp_voice commands that administrators set the feature up with."""

from datetime import datetime
from typing import Optional

import discord
from discord import app_commands

from src.cogs.features.temp_voice.groups import temp_voice
from src.cogs.features.temp_voice.shared import ENVC_PREFIX
from src.cogs.features.temp_voice.shared import TZ_OFFSET
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class AdminCommands:
    """Setup, status and disable."""

    @temp_voice.command(
        name="setup", description="Set the channel that creates temporary voice rooms"
    )
    @app_commands.describe(
        trigger="Joining this channel creates a temporary voice room",
        category="Category for new rooms (defaults to the trigger channel's)",
        name_template="Room name; {username} is replaced by the member's name",
    )
    @localized("interaction")
    async def setup(
        self,
        interaction: discord.Interaction,
        trigger: discord.VoiceChannel,
        category: Optional[discord.CategoryChannel] = None,
        name_template: Optional[str] = None,
    ) -> None:
        """Set the room that triggers a temporary voice channel."""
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
                tx("temp_voice.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        name_template = name_template or tx("temp_voice.s_room")
        if len(name_template) > 100:
            await interaction.followup.send(
                tx("temp_voice.failed_the_name_template_must_not"), ephemeral=True
            )
            return

        resolved_category_id = category.id if category else trigger.category_id

        await run_storage(
            self.service.save_guild_config,
            guild_id=interaction.guild.id,
            trigger_channel_id=trigger.id,
            category_id=resolved_category_id,
            name_template=name_template,
        )

        category_display = (
            category.name
            if category
            else (
                trigger.category.name
                if trigger.category
                else tx("temp_voice.no_category_root")
            )
        )

        embed = discord.Embed(
            title=tx("temp_voice.success_temporary_voice_channels_configured"),
            color=discord.Color.from_rgb(46, 204, 113),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("temp_voice.trigger_channel"), value=trigger.mention, inline=True
        )
        embed.add_field(
            name=tx("temp_voice.channel_category"), value=category_display, inline=True
        )
        embed.add_field(
            name=tx("temp_voice.name_template"),
            value=tx(
                "temp_voice.example",
                v0=(name_template),
                v1=(name_template.replace("{username}", interaction.user.display_name)),
            ),
            inline=False,
        )
        embed.add_field(
            name=tx("temp_voice.user_command_prefix"),
            value=tx(
                "temp_voice.use_help_for_instructions",
                v0=(ENVC_PREFIX),
                v1=(ENVC_PREFIX),
            ),
            inline=False,
        )
        embed.set_footer(
            text=tx(
                "temp_voice.configured_by_server",
                v0=(interaction.user),
                v1=(interaction.guild.name),
            )
        )
        await interaction.followup.send(embed=embed)

    @temp_voice.command(
        name="status", description="Show this server's temporary voice settings"
    )
    @localized("interaction")
    async def status(self, interaction: discord.Interaction) -> None:
        """Show the temporary voice channel settings."""
        await interaction.response.defer(thinking=True, ephemeral=True)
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
                tx("temp_voice.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        config = await run_storage(self.service.get_guild_config, interaction.guild.id)
        if not config:
            await interaction.followup.send(
                tx("temp_voice.info_temporary_voice_channels_are_not"),
                ephemeral=True,
            )
            return

        trigger_ch = interaction.guild.get_channel(config["trigger_channel_id"])
        category_id = config.get("category_id")
        category = interaction.guild.get_channel(category_id) if category_id else None
        active_channels = await run_storage(
            self.service.get_guild_channels, interaction.guild.id
        )

        embed = discord.Embed(
            title=tx("temp_voice.info_temporary_voice_channel_status"),
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("temp_voice.trigger_channel"),
            value=(
                trigger_ch.mention
                if trigger_ch
                else tx("temp_voice.deleted_id", v0=(config["trigger_channel_id"]))
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("temp_voice.channel_category"),
            value=category.name if category else tx("temp_voice.no_category_root"),
            inline=True,
        )
        embed.add_field(
            name=tx("temp_voice.name_template"),
            value=tx(
                "temp_voice.value",
                v0=(config.get("name_template", tx("temp_voice.s_room"))),
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("temp_voice.active_temporary_channels"),
            value=str(len(active_channels)),
            inline=True,
        )
        embed.set_footer(text=tx("temp_voice.server", v0=(interaction.guild.name)))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @temp_voice.command(
        name="disable", description="Turn off temporary voice channels in this server"
    )
    @localized("interaction")
    async def disable(self, interaction: discord.Interaction) -> None:
        """Turn temporary voice channels off."""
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
                tx("temp_voice.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        config = await run_storage(self.service.get_guild_config, interaction.guild.id)
        if not config:
            await interaction.followup.send(
                tx("temp_voice.info_temporary_voice_channels_are_not_c97b22"),
                ephemeral=True,
            )
            return

        await run_storage(self.service.remove_guild_config, interaction.guild.id)
        await interaction.followup.send(
            tx("temp_voice.success_temporary_voice_channels_disabled_in")
        )

    # ── Listeners ─────────────────────────────────────────────────────
