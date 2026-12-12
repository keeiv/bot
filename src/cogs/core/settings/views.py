"""The menus of the settings panel: categories, channel choice and the anti-spam switch."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import Any, TYPE_CHECKING

import discord
from discord import ui

from src.services.config_manager import get_guild_log_channel
from src.services.config_manager import get_guild_report_channel
from src.services.config_manager import set_guild_log_channel
from src.services.config_manager import set_guild_report_channel
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.localized_ui import LocalizedView
from src.utils.storage_worker import run_storage

TZ_OFFSET = timezone(timedelta(hours=8))

# The setting categories
if TYPE_CHECKING:
    from src.cogs.core.settings import Settings


SETTING_CATEGORIES = (
    "log_channel",
    "report_channel",
    "anti_spam",
    "welcome",
    "age_guard",
    "overview",
)


def setting_options() -> list[discord.SelectOption]:
    return [
        discord.SelectOption(
            label=tx(f"settings.category.{value}"),
            value=value,
            description=tx(f"settings.category.{value}.description"),
        )
        for value in SETTING_CATEGORIES
    ]


# ── Select for choosing a channel ─────────────────────────────────


class ChannelSelectView(LocalizedView):
    """View for choosing a channel."""

    i18n = {
        "cancel_button.label": "settings.cancel",
        "channel_select.placeholder": "settings.channel_placeholder",
    }

    def __init__(self, setting_key: str, cog: "Settings") -> None:
        super().__init__(timeout=120)
        self.setting_key = setting_key
        self.cog = cog

    @ui.select(
        cls=ui.ChannelSelect[Any],
        placeholder="Choose a text channel…",
        channel_types=[discord.ChannelType.text],
        min_values=1,
        max_values=1,
    )
    @localized("interaction")
    async def channel_select(
        self, interaction: discord.Interaction, select: ui.ChannelSelect[Any]
    ) -> None:
        """A channel was chosen."""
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
        channel = select.values[0]

        if self.setting_key == "log_channel":
            await run_storage(set_guild_log_channel, interaction.guild_id, channel.id)
            label = tx("settings.log_channel")
        elif self.setting_key == "report_channel":
            await run_storage(
                set_guild_report_channel, interaction.guild_id, channel.id
            )
            label = tx("settings.report_channel")
        else:
            await interaction.followup.send(
                tx("settings.failed_unknown_setting"), ephemeral=True
            )
            return

        embed = discord.Embed(
            title=tx("bot_appearance.success_updated", v0=(label)),
            description=tx("settings.set_to", v0=(channel.mention)),
            color=discord.Color.from_rgb(46, 204, 113),
            timestamp=datetime.now(TZ_OFFSET),
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        self.stop()

    @ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    @localized("interaction")
    async def cancel_button(
        self, interaction: discord.Interaction, button: ui.Button[Any]
    ) -> None:
        await interaction.response.send_message(
            tx("settings.info_cancelled"), ephemeral=True
        )
        self.stop()


# ── Anti-spam toggle ──────────────────────────────────────────────


class AntiSpamToggleView(LocalizedView):
    """Anti-spam on/off toggle."""

    i18n = {
        "toggle_button.label": "settings.toggle",
        "back_button.label": "settings.back",
    }

    def __init__(self, guild_id: int, current_enabled: bool, cog: "Settings") -> None:
        super().__init__(timeout=120)
        self.guild_id = guild_id
        self.cog = cog
        self.current_enabled = current_enabled
        # Update the button label
        if current_enabled:
            self.toggle_button.label = tx("settings.disable_spam_protection")
            self.toggle_button.style = discord.ButtonStyle.danger
        else:
            self.toggle_button.label = tx("settings.enable_spam_protection")
            self.toggle_button.style = discord.ButtonStyle.success

    @ui.button(label="Toggle", style=discord.ButtonStyle.primary)
    @localized("interaction")
    async def toggle_button(
        self, interaction: discord.Interaction, button: ui.Button[Any]
    ) -> None:
        """Turn anti-spam on or off."""
        await interaction.response.defer(thinking=True, ephemeral=True)
        anti_spam_cog = self.cog.bot.get_cog("AntiSpam")
        if not anti_spam_cog or not hasattr(anti_spam_cog, "manager"):
            await interaction.followup.send(
                tx("settings.failed_spam_protection_module_is_not"), ephemeral=True
            )
            return

        new_state = not self.current_enabled
        await run_storage(
            anti_spam_cog.manager.update_settings,
            self.guild_id,
            {"enabled": new_state},
        )

        status = tx("settings.enabled_0ae5c7") if new_state else tx("settings.disabled")
        embed = discord.Embed(
            title=tx("settings.success_spam_protection", v0=(status)),
            color=(
                discord.Color.from_rgb(46, 204, 113)
                if new_state
                else discord.Color.from_rgb(231, 76, 60)
            ),
            timestamp=datetime.now(TZ_OFFSET),
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        self.stop()

    @ui.button(label="Back", style=discord.ButtonStyle.secondary)
    @localized("interaction")
    async def back_button(
        self, interaction: discord.Interaction, button: ui.Button[Any]
    ) -> None:
        await interaction.response.send_message(
            tx("settings.info_returned"), ephemeral=True
        )
        self.stop()


# ── Main menu ─────────────────────────────────────────────────────


class SettingsMenuView(LocalizedView):
    """Main menu of the settings dashboard."""

    i18n = {"category_select.placeholder": "settings.category_placeholder"}

    def __init__(self, cog: "Settings") -> None:
        super().__init__(timeout=180)
        self.category_select.options = setting_options()
        self.cog = cog

    @ui.select(
        placeholder="Choose settings to view or change…",
        options=[
            discord.SelectOption(label=value, value=value)
            for value in SETTING_CATEGORIES
        ],
    )
    @localized("interaction")
    async def category_select(
        self, interaction: discord.Interaction, select: ui.Select[Any]
    ) -> None:
        """A setting category was chosen."""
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
        value = select.values[0]
        guild_id = interaction.guild_id

        if value == "overview":
            embed = await self.cog.build_overview_embed(interaction.guild)
            await interaction.followup.send(embed=embed, ephemeral=True)

        elif value == "log_channel":
            current = await run_storage(get_guild_log_channel, guild_id)
            embed = discord.Embed(
                title=tx("settings.settings_log_channel"),
                description=tx(
                    "settings.current_setting",
                    v0=(
                        f"<#{current}>"
                        if current
                        else tx("settings.not_configured_79aacc")
                    ),
                ),
                color=discord.Color.from_rgb(52, 152, 219),
            )
            embed.add_field(
                name=tx("settings.description"),
                value=tx("settings.the_log_channel_receives_message_edit"),
                inline=False,
            )
            view = ChannelSelectView("log_channel", self.cog)
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)

        elif value == "report_channel":
            current = await run_storage(get_guild_report_channel, guild_id)
            embed = discord.Embed(
                title=tx("settings.settings_report_channel"),
                description=tx(
                    "settings.current_setting",
                    v0=(
                        f"<#{current}>"
                        if current
                        else tx("settings.not_configured_79aacc")
                    ),
                ),
                color=discord.Color.from_rgb(52, 152, 219),
            )
            embed.add_field(
                name=tx("settings.description"),
                value=tx("settings.the_report_channel_receives_messages_reported"),
                inline=False,
            )
            view = ChannelSelectView("report_channel", self.cog)
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)

        elif value == "anti_spam":
            embed, view = self.cog.build_anti_spam_panel(guild_id)
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)

        elif value == "welcome":
            embed = self.cog.build_welcome_embed(guild_id)
            await interaction.followup.send(embed=embed, ephemeral=True)

        elif value == "age_guard":
            embed = await run_storage(self.cog.build_age_guard_embed, guild_id)
            await interaction.followup.send(embed=embed, ephemeral=True)


# ── The cog ───────────────────────────────────────────────────────
