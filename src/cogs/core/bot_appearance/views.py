"""The approve and reject buttons a developer reviews an appearance change with."""

from typing import Any, TYPE_CHECKING

import discord
from discord import ui

from src.config.constants import DEVELOPER_IDS
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.localized_ui import LocalizedView

if TYPE_CHECKING:
    from src.cogs.core.bot_appearance import BotAppearance


class AppearanceApprovalView(LocalizedView):
    """View for reviewing an appearance change."""

    i18n = {
        "approve_button.label": "bot_appearance.approve",
        "reject_button.label": "bot_appearance.reject",
    }

    def __init__(self, request_id: str, cog: "BotAppearance") -> None:
        super().__init__(timeout=None)
        self.request_id = request_id
        self.cog = cog

    @ui.button(label="Approve", style=discord.ButtonStyle.success)
    @localized("interaction")
    async def approve_button(
        self, interaction: discord.Interaction, button: ui.Button[Any]
    ) -> None:
        """Approve the change."""
        if interaction.user.id not in DEVELOPER_IDS:
            await interaction.response.send_message(
                tx("blacklist.denied_appeal_review_permission_is_required"),
                ephemeral=True,
            )
            return
        await self.cog.handle_approval(interaction, self.request_id, approved=True)

    @ui.button(label="Reject", style=discord.ButtonStyle.danger)
    @localized("interaction")
    async def reject_button(
        self, interaction: discord.Interaction, button: ui.Button[Any]
    ) -> None:
        """Reject the change."""
        if interaction.user.id not in DEVELOPER_IDS:
            await interaction.response.send_message(
                tx("blacklist.denied_appeal_review_permission_is_required"),
                ephemeral=True,
            )
            return
        await self.cog.handle_approval(interaction, self.request_id, approved=False)
