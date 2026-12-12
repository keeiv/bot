"""/pet commands for the pack, the shop and raising a companion."""

from typing import Optional

import discord
from discord import app_commands

from src.cogs.games.pet.choices import NATURE_CHOICES
from src.cogs.games.pet.choices import SHOP_CHOICES
from src.cogs.games.pet.choices import STAT_CHOICES
from src.cogs.games.pet.groups import pet
from src.cogs.games.pet.panel import call
from src.cogs.games.pet.panel import COLORS
from src.cogs.games.pet.panel import items_text
from src.services import pet_rules as rules
from src.services.pet_card import form_name
from src.services.pet_service import PetError
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class RaisingCommands:
    """The pack, the shop, breakthroughs, training and natures."""

    # ── pack and shop ─────────────────────────────────────────────────
    @pet.command(name="bag", description="Show your coins and materials")
    @localized("interaction")
    async def bag(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            view = await call(self.service.view, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        embed = discord.Embed(
            title=tx("pet.bag_title", name=view["pet"]["name"]),
            color=COLORS[view["pet"]["species"]],
        )
        embed.add_field(
            name=tx("pet.bag_coins"), value=str(view["coins"]), inline=False
        )
        held = [
            tx(
                "pet.item",
                name=tx(f"pet.material.{material}"),
                amount=view["bag"].get(material, 0),
            )
            for material in rules.MATERIALS
            if view["bag"].get(material)
        ]
        embed.add_field(
            name=tx("pet.bag_materials"),
            value="\n".join(held) or tx("pet.bag_empty"),
            inline=False,
        )
        sold = ", ".join(tx(f"pet.material.{material}") for material in rules.SHOP)
        embed.set_footer(text=tx("pet.bag_shop", items=sold))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @pet.command(name="shop", description="Buy common materials with coins")
    @app_commands.describe(item="What to buy", amount="How many, 1 to 99")
    @app_commands.choices(item=SHOP_CHOICES)
    @localized("interaction")
    async def shop(
        self,
        interaction: discord.Interaction,
        item: str,
        amount: app_commands.Range[int, 1, 99] = 1,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            result = await call(self.service.buy, interaction.user.id, item, amount)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        await interaction.followup.send(
            tx(
                "pet.bought",
                item=items_text({item: amount}),
                price=result["price"],
            ),
            ephemeral=True,
        )

    # ── raising ───────────────────────────────────────────────────────
    @pet.command(
        name="breakthrough",
        description="Raise the level cap; past Lv 90, gain 2 levels",
    )
    @localized("interaction")
    async def breakthrough(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.breakthrough, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view, pet = result["view"], result["view"]["pet"]
        line = (
            tx("pet.broke_through_late", name=pet["name"], level=pet["level"])
            if result["late"]
            else tx("pet.broke_through", name=pet["name"], cap=result["cap"])
        )
        await self._milestones(interaction, view)
        await self._show(interaction, view, [line])

    @pet.command(
        name="train", description="Raise one aptitude by a point with materials"
    )
    @app_commands.describe(stat="Which aptitude to raise")
    @app_commands.choices(stat=STAT_CHOICES)
    @localized("interaction")
    async def train(self, interaction: discord.Interaction, stat: str) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.train, interaction.user.id, stat)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view = result["view"]
        await self._show(
            interaction,
            view,
            [
                tx(
                    "pet.trained",
                    name=view["pet"]["name"],
                    stat=tx(f"pet.stat.{stat}"),
                    value=result["value"],
                    cap=result["cap"],
                )
            ],
        )

    @pet.command(
        name="nature", description="Change your companion's nature, once in 7 days"
    )
    @app_commands.describe(
        target="Choose the nature (2 Streamsilver more); leave empty for a random one"
    )
    @app_commands.choices(target=NATURE_CHOICES)
    @localized("interaction")
    async def nature(
        self, interaction: discord.Interaction, target: Optional[str] = None
    ) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.change_nature, interaction.user.id, target)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view, pet = result["view"], result["view"]["pet"]
        await self._show(
            interaction,
            view,
            [
                tx(
                    "pet.nature_changed",
                    name=pet["name"],
                    before=tx(f"pet.nature.{result['before']}"),
                    after=tx(f"pet.nature.{pet['nature']}"),
                )
            ],
        )

    @pet.command(
        name="mutate", description="Mutate at Lv 70 with Streamsilver and Corona Gold"
    )
    @localized("interaction")
    async def mutate(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.mutate, interaction.user.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        view, pet = result["view"], result["view"]["pet"]
        await self._achieve(interaction, "pet_mutation")
        await self._show(
            interaction,
            view,
            [
                tx(
                    "pet.mutated",
                    name=pet["name"],
                    form=form_name(pet["species"], view["stage"], True),
                )
            ],
        )
