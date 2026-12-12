"""/pet commands with other members: duels, the ranking and the guide."""

import discord
from discord import app_commands

from src.cogs.games.pet.groups import pet
from src.cogs.games.pet.panel import call
from src.cogs.games.pet.panel import COLORS
from src.cogs.games.pet.panel import growth_lines
from src.cogs.games.pet.panel import QUIET
from src.services import pet_rules as rules
from src.services.pet_card import form_name
from src.services.pet_service import PetError
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class SocialCommands:
    """Duels, the ranking and the guide."""

    # ── with other members ────────────────────────────────────────────
    @pet.command(
        name="duel", description="A friendly match against a member's companion"
    )
    @app_commands.describe(member="Whose companion to face")
    @localized("interaction")
    async def duel(
        self, interaction: discord.Interaction, member: discord.User
    ) -> None:
        await interaction.response.defer()
        try:
            result = await call(self.service.duel, interaction.user.id, member.id)
        except PetError as error:
            await self._refuse(interaction, error)
            return
        sides = (result["mine"], result["theirs"])
        winner = sides[0 if result["won"] else 1]
        embed = discord.Embed(
            title=tx(
                "pet.duel_title",
                mine=sides[0]["pet"]["name"],
                theirs=sides[1]["pet"]["name"],
            ),
            description=tx(
                "pet.duel_won",
                winner=winner["pet"]["name"],
                rounds=result["fight"]["rounds"],
                left=result["fight"]["left"][0 if result["won"] else 1],
            ),
            color=COLORS[winner["pet"]["species"]],
        )
        for side, owner in zip(sides, (interaction.user, member)):
            pet = side["pet"]
            embed.add_field(
                name=f"{pet['name']} ({owner.display_name})",
                value=tx(
                    "pet.duel_side",
                    level=pet["level"],
                    form=form_name(pet["species"], side["stage"], pet["mutated"]),
                    power=side["power"],
                ),
                inline=True,
            )
        embed.set_footer(text=tx("pet.duel_note", owner=member.display_name))
        lines = growth_lines(result, result["mine"])
        await interaction.followup.send(
            content="\n".join(lines) or None, embed=embed, allowed_mentions=QUIET
        )

    @pet.command(name="rank", description="The strongest companions in this server")
    @localized("interaction")
    async def rank(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None or self.bot.get_guild(guild.id) is None:
            await interaction.response.send_message(
                tx("pet.rank_server_only"), ephemeral=True
            )
            return
        await interaction.response.defer()
        try:
            rows = await call(
                self.service.ranking, [member.id for member in guild.members]
            )
        except PetError as error:
            await self._refuse(interaction, error)
            return
        lines = []
        for place, row in enumerate(rows, 1):
            member = guild.get_member(row["user_id"])
            lines.append(
                tx(
                    "pet.rank_row",
                    place=place,
                    name=row["name"],
                    level=row["level"],
                    form=form_name(
                        row["species"], rules.stage_of(row["level"]), row["mutated"]
                    ),
                    power=row["power"],
                    owner=member.display_name if member else row["user_id"],
                )
            )
        embed = discord.Embed(
            title=tx("pet.rank_title"),
            description="\n".join(lines) or tx("pet.rank_empty"),
            color=COLORS["nova"],
        )
        await interaction.followup.send(embed=embed, allowed_mentions=QUIET)

    @pet.command(name="guide", description="How companions work")
    @localized("interaction")
    async def guide(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title=tx("pet.guide.title"),
            description=tx("pet.guide.start"),
            color=COLORS["fable"],
        )
        for section in ("needs", "trips", "growth", "nature", "fair"):
            embed.add_field(
                name=tx(f"pet.guide.{section}_name"),
                value=tx(f"pet.guide.{section}"),
                inline=False,
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)
