"""/pet commands for adopting a companion and sending it out."""

from typing import Optional

import discord
from discord import app_commands

from src.cogs.games.pet.choices import SPECIES_CHOICES
from src.cogs.games.pet.choices import TRIP_CHOICES
from src.cogs.games.pet.choices import ZONE_CHOICES
from src.cogs.games.pet.groups import pet
from src.cogs.games.pet.panel import call
from src.cogs.games.pet.panel import growth_lines
from src.cogs.games.pet.panel import items_text
from src.services.pet_service import PetError
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class JourneyCommands:
    """Adopting, the panel, expeditions and bosses."""

    # ── beginning ─────────────────────────────────────────────────────
    @pet.command(name="adopt", description="Adopt your companion: Fable, Ark or Nova")
    @app_commands.describe(
        species="Which companion to adopt",
        name="Its name, 1 to 12 characters (defaults to the species name)",
    )
    @app_commands.choices(species=SPECIES_CHOICES)
    @localized("interaction")
    async def adopt(
        self, interaction: discord.Interaction, species: str, name: Optional[str] = None
    ) -> None:
        await interaction.response.defer()
        try:
            view = await call(
                self.service.adopt,
                interaction.user.id,
                species,
                name or tx(f"pet.species.{species}"),
            )
        except PetError as error:
            await self._refuse(interaction, error)
            return
        pet = view["pet"]
        await self._achieve(interaction, "pet_adopt")
        await self._show(
            interaction,
            view,
            [
                tx(
                    "pet.adopted",
                    name=pet["name"],
                    species=tx(f"pet.species.{species}"),
                    nature=tx(f"pet.nature.{pet['nature']}"),
                ),
                tx(f"pet.about.{species}"),
            ],
        )

    @pet.command(name="panel", description="Show your companion and care for it")
    @localized("interaction")
    async def panel_command(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            view = await call(self.service.view, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        await self._show(interaction, view)

    @pet.command(name="recall", description="Call home a companion that wandered off")
    @localized("interaction")
    async def recall(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            view = await call(self.service.recall, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        await self._show(
            interaction, view, [tx("pet.recalled", name=view["pet"]["name"])]
        )

    @pet.command(name="rename", description="Rename your companion (100 coins)")
    @app_commands.describe(name="The new name, 1 to 12 characters")
    @localized("interaction")
    async def rename(self, interaction: discord.Interaction, name: str) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            view = await call(self.service.rename, interaction.user.id, name)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        await interaction.followup.send(
            tx("pet.renamed", name=view["pet"]["name"]), ephemeral=True
        )

    @pet.command(name="daily", description="Check in for coins once a day")
    @localized("interaction")
    async def daily(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            result = await call(self.service.daily, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        lines = [tx("pet.daily", streak=result["streak"], coins=result["coins"])]
        if result["loot"]:
            lines.append(items_text(result["loot"]))
        lines += growth_lines(result, result["view"])
        await interaction.followup.send("\n".join(lines), ephemeral=True)

    # ── expeditions ───────────────────────────────────────────────────
    @pet.command(name="expedition", description="Send your companion on an expedition")
    @app_commands.describe(
        zone="Where to go (new zones open with your keeper level)",
        duration="How long it stays out",
    )
    @app_commands.choices(zone=ZONE_CHOICES, duration=TRIP_CHOICES)
    @localized("interaction")
    async def expedition(
        self, interaction: discord.Interaction, zone: str, duration: str
    ) -> None:
        await interaction.response.defer()
        try:
            view = await call(
                self.service.depart, interaction.user.id, zone, float(duration)
            )
        except PetError as error:
            await self._refuse(interaction, error)
            return
        await self._show(
            interaction,
            view,
            [
                tx(
                    "pet.departed",
                    name=view["pet"]["name"],
                    zone=tx(f"pet.zone.{zone}"),
                    until=int(view["trip"]["ends"]),
                )
            ],
        )

    @pet.command(name="collect", description="Collect what an expedition found")
    @localized("interaction")
    async def collect(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.collect, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view = result["view"]
        await self._milestones(interaction, view)
        await self._show(
            interaction, view, self.collected_lines(result) + growth_lines(result, view)
        )

    @pet.command(name="boss", description="Fight a zone's guardian, once a day each")
    @app_commands.describe(zone="Whose guardian to fight")
    @app_commands.choices(zone=ZONE_CHOICES)
    @localized("interaction")
    async def boss(self, interaction: discord.Interaction, zone: str) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.challenge, interaction.user.id, zone)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view, name = result["view"], result["view"]["pet"]["name"]
        zone_name = tx(f"pet.zone.{zone}")
        if not result["won"]:
            await self._show(
                interaction, view, [tx("pet.boss_lost", name=name, zone=zone_name)]
            )
            return
        loot = items_text(result["loot"]) or tx("pet.found_nothing")
        lines = [
            tx(
                "pet.boss_won",
                name=name,
                zone=zone_name,
                rounds=result["fight"]["rounds"],
            ),
            tx("pet.found_value", coins=result["coins"], loot=loot),
        ]
        await self._milestones(interaction, view)
        await self._show(interaction, view, lines + growth_lines(result, view))
