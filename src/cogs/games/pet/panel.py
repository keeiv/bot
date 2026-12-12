"""The companion panel: its text, its picture and the buttons under it."""

import asyncio
import logging
from typing import Any, Optional, TYPE_CHECKING

import discord
from discord import ui

from src.services import pet_rules as rules
from src.services.pet_card import form_name
from src.services.pet_card import status_card
from src.services.pet_service import PetError
from src.utils.document_store import StorageError
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.localized_ui import LocalizedView
from src.utils.storage_worker import run_storage

if TYPE_CHECKING:
    from src.cogs.games.pet import Pet

log = logging.getLogger(__name__)

COLORS = {
    "fable": discord.Color.from_rgb(233, 161, 77),
    "ark": discord.Color.from_rgb(66, 169, 164),
    "nova": discord.Color.from_rgb(255, 212, 79),
}
QUIET = discord.AllowedMentions.none()


async def call(function: Any, *args: Any) -> Any:
    """Run one storage step; a storage failure reads like any other refusal."""
    try:
        return await run_storage(function, *args)
    except StorageError:
        log.exception("Companion storage failed")
        raise PetError("storage") from None


def items_text(items: dict[str, int]) -> str:
    return ", ".join(
        tx("pet.item", name=tx(f"pet.material.{material}"), amount=items[material])
        for material in rules.MATERIALS
        if items.get(material)
    )


def refusal(error: PetError) -> str:
    values = dict(error.values)
    if error.code == "short":
        values = {"need": items_text(values["short"])}
    return tx(f"pet.error.{error.code}", **values)


def growth_lines(result: dict[str, Any], view: dict[str, Any]) -> list[str]:
    """What a step taught: levels, a new form, the cap, the keeper's level."""
    pet, lines = view["pet"], []
    if result.get("levels"):
        lines.append(tx("pet.level_up", name=pet["name"], level=pet["level"]))
    if result.get("evolved"):
        form = form_name(pet["species"], view["stage"], pet["mutated"])
        lines.append(tx("pet.evolved", name=pet["name"], form=form))
    if result.get("capped") and view["at_cap"]:
        lines.append(tx("pet.hit_cap"))
    if result.get("owner_levels"):
        lines.append(tx("pet.keeper_up", level=view["owner"]["level"]))
    return lines


def status_line(view: dict[str, Any]) -> str:
    pet, trip = view["pet"], view["trip"]
    if view["away"]:
        return tx("pet.panel.away")
    if trip:
        zone = tx(f"pet.zone.{trip['zone']}")
        if view["now"] >= trip["ends"]:
            return tx("pet.panel.trip_done", zone=zone)
        return tx("pet.panel.trip", zone=zone, until=int(trip["ends"]))
    if pet.get("nap"):
        return tx("pet.panel.napping", until=int(pet["nap"]))
    if (pet["satiety"] + pet["mood"]) / 2 < rules.SULK_BELOW:
        return tx("pet.panel.sulking")
    return tx("pet.panel.home")


def next_line(view: dict[str, Any]) -> str:
    pet, step = view["pet"], view["next_break"]
    if view["xp_needed"]:
        return tx(
            "pet.panel.next_level",
            left=view["xp_needed"] - pet["xp"],
            level=pet["level"] + 1,
        )
    if step is None:
        return tx("pet.panel.next_none")
    return tx(
        "pet.panel.next_break", at=step.at, owner=step.owner, cost=items_text(step.cost)
    )


async def panel(
    view: dict[str, Any], lines: Optional[list[str]] = None
) -> tuple[discord.Embed, discord.File]:
    pet, owner = view["pet"], view["owner"]
    embed = discord.Embed(
        title=pet["name"],
        description="\n".join(lines) if lines else None,
        color=COLORS[pet["species"]],
    )
    embed.add_field(name=tx("pet.panel.status"), value=status_line(view), inline=False)
    embed.add_field(
        name=tx("pet.panel.keeper"),
        value=tx(
            "pet.panel.keeper_value" if owner["needed"] else "pet.panel.keeper_max",
            level=owner["level"],
            into=owner["into"],
            needed=owner["needed"],
            coins=view["coins"],
        ),
        inline=True,
    )
    embed.add_field(name=tx("pet.panel.next"), value=next_line(view), inline=True)
    embed.set_image(url="attachment://pet.png")
    embed.set_footer(text=tx("pet.panel.footer"))
    card = await asyncio.to_thread(status_card, view)
    return embed, discord.File(card, filename="pet.png")


class PanelView(LocalizedView):
    """The buttons under a companion's card; only its keeper may press them."""

    i18n = {
        "feed.label": "pet.button.feed",
        "play.label": "pet.button.play",
        "nap.label": "pet.button.nap",
        "collect.label": "pet.button.collect",
        "refresh.label": "pet.button.refresh",
        "recall.label": "pet.button.recall",
    }

    def __init__(self, cog: "Pet", owner_id: int, view: dict[str, Any]) -> None:
        super().__init__(timeout=900)
        self.cog = cog
        self.owner_id = owner_id
        if view["away"]:
            for button in (self.feed, self.play, self.nap, self.collect):
                self.remove_item(button)
        else:
            self.remove_item(self.recall)
            self.collect.disabled = not view["trip"]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self._not_yours(interaction)
        return False

    @localized("interaction")
    async def _not_yours(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(tx("pet.not_yours"), ephemeral=True)

    async def _act(
        self, interaction: discord.Interaction, action: Any, message: Optional[str]
    ) -> None:
        await interaction.response.defer()
        try:
            result = await call(action, self.owner_id)
        except PetError as error:
            await interaction.followup.send(refusal(error), ephemeral=True)
            return
        view = result.get("view", result)
        lines = [tx(message, name=view["pet"]["name"])] if message else []
        if "loot" in result:
            lines = self.cog.collected_lines(result)
        lines += growth_lines(result, view)
        embed, card = await panel(view, lines)
        await interaction.edit_original_response(
            embed=embed,
            attachments=[card],
            view=PanelView(self.cog, self.owner_id, view),
        )

    @ui.button(label="Feed", style=discord.ButtonStyle.primary)
    @localized("interaction")
    async def feed(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._act(interaction, self.cog.service.feed, "pet.fed")

    @ui.button(label="Play", style=discord.ButtonStyle.primary)
    @localized("interaction")
    async def play(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._act(interaction, self.cog.service.play, "pet.played")

    @ui.button(label="Rest", style=discord.ButtonStyle.secondary)
    @localized("interaction")
    async def nap(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._act(interaction, self.cog.service.nap, "pet.napped")

    @ui.button(label="Collect", style=discord.ButtonStyle.success)
    @localized("interaction")
    async def collect(
        self, interaction: discord.Interaction, button: ui.Button
    ) -> None:
        await self._act(interaction, self.cog.service.collect, None)

    @ui.button(label="Call it home", style=discord.ButtonStyle.success)
    @localized("interaction")
    async def recall(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._act(interaction, self.cog.service.recall, "pet.recalled")

    @ui.button(label="Refresh", style=discord.ButtonStyle.secondary)
    @localized("interaction")
    async def refresh(
        self, interaction: discord.Interaction, button: ui.Button
    ) -> None:
        await self._act(interaction, self.cog.service.view, None)
