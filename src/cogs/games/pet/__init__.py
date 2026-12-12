"""The companion game: the cog and the replies its commands share."""

import logging
from typing import Any, Optional

import discord
from discord.ext import commands

from src.cogs.games.pet.groups import pet
from src.cogs.games.pet.journey_commands import JourneyCommands
from src.cogs.games.pet.panel import items_text
from src.cogs.games.pet.panel import panel
from src.cogs.games.pet.panel import PanelView
from src.cogs.games.pet.panel import QUIET
from src.cogs.games.pet.panel import refusal
from src.cogs.games.pet.raising_commands import RaisingCommands
from src.cogs.games.pet.social_commands import SocialCommands
from src.services import pet_rules as rules
from src.services.pet_service import PetError
from src.services.pet_service import PetService
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_storage

log = logging.getLogger(__name__)


class Pet(
    JourneyCommands,
    RaisingCommands,
    SocialCommands,
    commands.Cog,
):
    """Raising a companion."""

    # The parts add their commands to these groups.
    pet = pet

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.service = PetService()

    # ── shared replies ────────────────────────────────────────────────
    async def _refuse(self, interaction: discord.Interaction, error: PetError) -> None:
        await interaction.followup.send(refusal(error), ephemeral=True)

    async def _show(
        self,
        interaction: discord.Interaction,
        view: dict[str, Any],
        lines: Optional[list[str]] = None,
    ) -> None:
        embed, card = await panel(view, lines)
        await interaction.followup.send(
            embed=embed,
            file=card,
            view=PanelView(self, interaction.user.id, view),
            allowed_mentions=QUIET,
        )

    def collected_lines(self, result: dict[str, Any]) -> list[str]:
        view = result["view"]
        loot = items_text(result["loot"]) or tx("pet.found_nothing")
        return [
            tx(
                "pet.collected",
                name=view["pet"]["name"],
                zone=tx(f"pet.zone.{result['zone']}"),
            ),
            tx("pet.found_value", coins=result["coins"], loot=loot),
        ]

    async def _achieve(
        self, interaction: discord.Interaction, achievement: str
    ) -> None:
        """Achievements belong to servers; a step taken in a DM earns none."""
        cog = self.bot.get_cog("Achievements")
        if cog is None or interaction.guild_id is None:
            return
        try:
            await run_storage(
                cog.service.unlock,
                interaction.user.id,
                interaction.guild_id,
                achievement,
            )
        except Exception:
            log.exception("Could not record the %s achievement", achievement)

    async def _milestones(
        self, interaction: discord.Interaction, view: dict[str, Any]
    ) -> None:
        if view["stage"] == 3:
            await self._achieve(interaction, "pet_final_form")
        if view["pet"]["level"] >= rules.PET_MAX_LEVEL:
            await self._achieve(interaction, "pet_max_level")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Pet(bot))
