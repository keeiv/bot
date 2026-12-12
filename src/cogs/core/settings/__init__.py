"""The /settings panel: the cog."""

import discord
from discord import app_commands
from discord.ext import commands

from src.cogs.core.settings.panels import Panels
from src.cogs.core.settings.views import SettingsMenuView
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class Settings(
    Panels,
    commands.Cog,
):
    """Server settings dashboard."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="settings", description="Open this server's settings dashboard"
    )
    @app_commands.default_permissions(administrator=True)
    @localized("interaction")
    async def settings(self, interaction: discord.Interaction) -> None:
        """Open the settings dashboard."""
        if interaction.guild is None:
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        embed = await self.build_overview_embed(interaction.guild)
        view = SettingsMenuView(self)
        await interaction.followup.send(embed=embed, view=view)

    # ── Embed builders ────────────────────────────────────────────────


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Settings(bot))
