"""/mhy commands for gift codes, statistics and challenge records."""

from datetime import datetime

import discord
from discord import app_commands

from src.cogs.features.genshin_cog.constants import TZ_OFFSET
from src.cogs.features.genshin_cog.groups import mhy_group
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class RecordCommands:
    """Gift codes, statistics and challenge records."""

    @mhy_group.command(
        name="redeem", description="Redeem a gift code for your linked game account"
    )
    @app_commands.describe(game="The game the code is for", code="The code to redeem")
    @app_commands.choices(
        game=[
            app_commands.Choice(name="Genshin Impact", value="genshin"),
            app_commands.Choice(name="Honkai: Star Rail", value="starrail"),
            app_commands.Choice(name="Zenless Zone Zero", value="zzz"),
            app_commands.Choice(name="Honkai Impact 3rd", value="honkai"),
        ]
    )
    @localized("interaction")
    async def mhy_redeem(
        self, interaction: discord.Interaction, game: str, code: str
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        try:
            results = await self.service.redeem_code(
                interaction.user.id, game, code.strip()
            )

            embed = discord.Embed(
                title=tx(
                    "genshin_cog.code_redemption_report",
                    v0=(self._get_game_display_name(game)),
                ),
                description=tx("genshin_cog.code", v0=(code)),
                color=discord.Color.from_rgb(155, 89, 182),
                timestamp=datetime.now(TZ_OFFSET),
            )

            for res in results:
                status_emoji = "" if res["success"] else ""
                embed.add_field(
                    name=f"{status_emoji} {res['nickname']} (`{res['uid']}`)",
                    value=res["message"],
                    inline=False,
                )

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            await interaction.followup.send(
                tx("genshin_cog.redemption_failed", v0=(str(e))), ephemeral=True
            )

    @mhy_group.command(
        name="stats",
        description="Show your game stats (achievements, days active, chests)",
    )
    @app_commands.describe(game="The game")
    @app_commands.choices(
        game=[
            app_commands.Choice(name="Genshin Impact", value="genshin"),
            app_commands.Choice(name="Honkai: Star Rail", value="starrail"),
            app_commands.Choice(name="Zenless Zone Zero", value="zzz"),
            app_commands.Choice(name="Honkai Impact 3rd", value="honkai"),
        ]
    )
    @localized("interaction")
    async def mhy_stats(self, interaction: discord.Interaction, game: str) -> None:
        await interaction.response.defer()

        try:
            stats = await self.service.get_stats(interaction.user.id, game)
            game_name = self._get_game_display_name(game)

            embed = discord.Embed(
                title=tx("genshin_cog.character_statistics", v0=(game_name)),
                color=discord.Color.from_rgb(142, 68, 173),
                timestamp=datetime.now(TZ_OFFSET),
            )

            embed.add_field(
                name=tx("genshin_cog.character_nickname"),
                value=stats["nickname"],
                inline=True,
            )
            embed.add_field(
                name=(
                    tx("genshin_cog.trailblaze_level")
                    if game == "starrail"
                    else (
                        tx("genshin_cog.inter_knot_level")
                        if game == "zzz"
                        else tx("genshin_cog.character_level")
                    )
                ),
                value=f"Lv.{stats['level']}",
                inline=True,
            )
            embed.add_field(
                name=tx("genshin_cog.active_days"),
                value=tx("audit_log.days", v0=(stats["days_active"])),
                inline=True,
            )

            if "achievements" in stats:
                embed.add_field(
                    name=tx("genshin_cog.achievements"),
                    value=f"{stats['achievements']}",
                    inline=True,
                )
            if "characters" in stats:
                embed.add_field(
                    name=tx("genshin_cog.characters_agents"),
                    value=f"{stats['characters']}",
                    inline=True,
                )
            if "chests_opened" in stats:
                embed.add_field(
                    name=tx("genshin_cog.chests_opened"),
                    value=f"{stats['chests_opened']}",
                    inline=True,
                )
            if "teapot_level" in stats and stats["teapot_level"] > 0:
                embed.add_field(
                    name=tx("genshin_cog.serenitea_pot_level"),
                    value=f"Lv.{stats['teapot_level']}",
                    inline=True,
                )
            if "bangboo_obtained" in stats:
                embed.add_field(
                    name=tx("genshin_cog.bangboo_obtained"),
                    value=f"{stats['bangboo_obtained']}",
                    inline=True,
                )

            await interaction.followup.send(embed=embed)

        except Exception as e:
            await interaction.followup.send(
                tx("genshin_cog.could_not_retrieve_statistics", v0=(str(e))),
                ephemeral=True,
            )

    @mhy_group.command(name="abyss", description="Show your current Abyss stats")
    @app_commands.describe(game="The game")
    @app_commands.choices(
        game=[
            app_commands.Choice(name="Genshin Impact", value="genshin"),
            app_commands.Choice(name="Honkai: Star Rail", value="starrail"),
            app_commands.Choice(name="Zenless Zone Zero", value="zzz"),
        ]
    )
    @localized("interaction")
    async def mhy_abyss(self, interaction: discord.Interaction, game: str) -> None:
        await interaction.response.defer()

        try:
            abyss = await self.service.get_abyss_stats(interaction.user.id, game)
            game_name = self._get_game_display_name(game)

            embed = discord.Embed(
                title=tx("genshin_cog.abyss_challenge_progress", v0=(game_name)),
                color=discord.Color.from_rgb(230, 126, 34),
                timestamp=datetime.now(TZ_OFFSET),
            )

            if game == "genshin":
                if not abyss["is_unlock"]:
                    embed.description = tx(
                        "genshin_cog.spiral_abyss_has_not_been_unlocked"
                    )
                else:
                    embed.add_field(
                        name=tx("genshin_cog.deepest_floor_reached"),
                        value=f"{abyss['max_floor']}",
                        inline=True,
                    )
                    embed.add_field(
                        name=tx("genshin_cog.total_stars"),
                        value=f"⭐ {abyss['total_stars']}",
                        inline=True,
                    )
                    embed.add_field(
                        name=tx("genshin_cog.battles_wins"),
                        value=tx(
                            "genshin_cog.battles_wins_29eccf",
                            v0=(abyss["total_battles"]),
                            v1=(abyss["total_wins"]),
                        ),
                        inline=True,
                    )

            elif game == "starrail":
                embed.add_field(
                    name=tx("genshin_cog.memory_of_chaos_moc"),
                    value=(
                        tx(
                            "genshin_cog.season_progress_stars",
                            v0=(abyss["moc_name"]),
                            v1=(abyss["moc_max"]),
                            v2=(abyss["moc_stars"]),
                        )
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.pure_fiction_pf"),
                    value=(
                        tx(
                            "genshin_cog.season_progress_stars",
                            v0=(abyss["pf_name"]),
                            v1=(abyss["pf_max"]),
                            v2=(abyss["pf_stars"]),
                        )
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.apocalyptic_shadow_as"),
                    value=(
                        tx(
                            "genshin_cog.season_progress_stars",
                            v0=(abyss["shadow_name"]),
                            v1=(abyss["shadow_max"]),
                            v2=(abyss["shadow_stars"]),
                        )
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.anomaly_arbitration_aa"),
                    value=(
                        tx(
                            "genshin_cog.season_progress_stars",
                            v0=(abyss["anomaly_name"]),
                            v1=(abyss["anomaly_max"]),
                            v2=(abyss["anomaly_stars"]),
                        )
                    ),
                    inline=True,
                )

            elif game == "zzz":
                embed.add_field(
                    name=tx("genshin_cog.shiyu_defense_progress"),
                    value=f"{abyss['shiyu_defense']}",
                    inline=False,
                )

            await interaction.followup.send(embed=embed)

        except Exception as e:
            await interaction.followup.send(
                tx("genshin_cog.could_not_retrieve_abyss_data", v0=(str(e))),
                ephemeral=True,
            )
