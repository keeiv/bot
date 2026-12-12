"""/mhy notes: real-time notes for each supported game."""

from datetime import datetime

import discord
from discord import app_commands

from src.cogs.features.genshin_cog.constants import TZ_OFFSET
from src.cogs.features.genshin_cog.groups import mhy_group
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class NotesCommands:
    """Real-time notes."""

    @mhy_group.command(
        name="notes",
        description="Show real-time notes for a game (resin, power, battery and so on)",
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
    async def mhy_notes(self, interaction: discord.Interaction, game: str) -> None:
        await interaction.response.defer()

        try:
            notes = await self.service.get_notes(interaction.user.id, game)

            if game == "genshin":
                embed = discord.Embed(
                    title=tx("genshin_cog.genshin_impact_real_time_notes"),
                    color=discord.Color.from_rgb(62, 155, 150),
                    timestamp=datetime.now(TZ_OFFSET),
                )
                embed.add_field(
                    name=tx("genshin_cog.original_resin"),
                    value=tx(
                        "genshin_cog.full_in",
                        v0=(notes["current_resin"]),
                        v1=(notes["max_resin"]),
                        v2=(self._format_seconds(notes["resin_recovery"])),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.realm_currency"),
                    value=f" **{notes['current_currency']} / {notes['max_currency']}**",
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.daily_commissions"),
                    value=tx(
                        "genshin_cog.bonus_reward",
                        v0=(notes["commissions"]),
                        v1=(notes["max_commissions"]),
                        v2=(
                            tx("genshin_cog.claimed")
                            if notes["commission_reward_claimed"]
                            else tx("genshin_cog.not_claimed")
                        ),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.weekly_boss_discounts"),
                    value=tx(
                        "genshin_cog.remaining",
                        v0=(notes["weekly_boss_discounts"]),
                        v1=(notes["max_weekly_boss_discounts"]),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.parametric_transformer"),
                    value=f"️ **{notes['transformer_recovery']}**",
                    inline=True,
                )

                exp_list = []
                completed_count = 0
                for exp in notes["expeditions"]:
                    remained = exp["remained"]
                    status_text = (
                        tx("genshin_cog.completed")
                        if remained <= 0
                        else tx(
                            "genshin_cog.remaining_6cdafb",
                            v0=(self._format_seconds(remained)),
                        )
                    )
                    exp_list.append(tx("genshin_cog.expedition", v0=(status_text)))
                    if remained <= 0:
                        completed_count += 1

                embed.add_field(
                    name=tx(
                        "genshin_cog.expeditions",
                        v0=(completed_count),
                        v1=(notes["max_expeditions"]),
                    ),
                    value=(
                        "\n".join(exp_list)
                        if exp_list
                        else tx("genshin_cog.no_active_expeditions")
                    ),
                    inline=False,
                )

            elif game == "starrail":
                embed = discord.Embed(
                    title=tx("genshin_cog.honkai_star_rail_real_time_notes"),
                    color=discord.Color.from_rgb(75, 121, 161),
                    timestamp=datetime.now(TZ_OFFSET),
                )
                embed.add_field(
                    name=tx("genshin_cog.trailblaze_power"),
                    value=tx(
                        "genshin_cog.full_in",
                        v0=(notes["current_stamina"]),
                        v1=(notes["max_stamina"]),
                        v2=(self._format_seconds(notes["stamina_recovery"])),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.reserved_trailblaze_power"),
                    value=f" **{notes['reserve_stamina']} / 2400**",
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.daily_training"),
                    value=tx(
                        "genshin_cog.points",
                        v0=(notes["train_score"]),
                        v1=(notes["max_train_score"]),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.simulated_universe"),
                    value=tx(
                        "genshin_cog.points",
                        v0=(notes["rogue_score"]),
                        v1=(notes["max_rogue_score"]),
                    ),
                    inline=True,
                )

                exp_list = []
                completed_count = 0
                for exp in notes["expeditions"]:
                    remained = exp["remained"]
                    status_text = (
                        tx("genshin_cog.completed")
                        if remained <= 0
                        else tx(
                            "genshin_cog.remaining_6cdafb",
                            v0=(self._format_seconds(remained)),
                        )
                    )
                    exp_name = exp["name"] or tx("genshin_cog.assignment")
                    exp_list.append(f"• {exp_name} - {status_text}")
                    if remained <= 0:
                        completed_count += 1

                embed.add_field(
                    name=tx(
                        "genshin_cog.assignments",
                        v0=(completed_count),
                        v1=(notes["max_expeditions"]),
                    ),
                    value=(
                        "\n".join(exp_list)
                        if exp_list
                        else tx("genshin_cog.no_active_assignments")
                    ),
                    inline=False,
                )

            elif game == "zzz":
                embed = discord.Embed(
                    title=tx("genshin_cog.zenless_zone_zero_real_time_notes"),
                    color=discord.Color.from_rgb(247, 223, 30),
                    timestamp=datetime.now(TZ_OFFSET),
                )
                embed.add_field(
                    name=tx("genshin_cog.battery_charge"),
                    value=tx(
                        "genshin_cog.full_in",
                        v0=(notes["battery"]),
                        v1=(notes["max_battery"]),
                        v2=(self._format_seconds(notes["battery_recovery"])),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.daily_activity"),
                    value=f" **{notes['engagement']} / 400**",
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.daily_scratch_card"),
                    value=tx(
                        "genshin_cog.value",
                        v0=(
                            tx("genshin_cog.completed_e99b48")
                            if notes["scratch_completed"]
                            else tx("genshin_cog.not_completed")
                        ),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.video_store_status"),
                    value=f" **{notes['video_store']}**",
                    inline=False,
                )

            elif game == "honkai":
                embed = discord.Embed(
                    title=tx("genshin_cog.honkai_impact_3rd_real_time_notes"),
                    color=discord.Color.from_rgb(233, 30, 99),
                    timestamp=datetime.now(TZ_OFFSET),
                )
                embed.add_field(
                    name=tx("genshin_cog.stamina"),
                    value=tx(
                        "genshin_cog.full_in",
                        v0=(notes["current_stamina"]),
                        v1=(notes["max_stamina"]),
                        v2=(self._format_seconds(notes["stamina_recovery"])),
                    ),
                    inline=True,
                )
                embed.add_field(
                    name=tx("genshin_cog.daily_missions"),
                    value=f" **{notes['train_score']}**",
                    inline=True,
                )

            embed.set_footer(
                text=tx(
                    "genshin_cog.uid_updated_at",
                    v0=(notes["uid"]),
                    v1=(datetime.now(TZ_OFFSET).strftime("%Y-%m-%d %H:%M:%S")),
                )
            )
            await interaction.followup.send(embed=embed)

        except Exception as e:
            await interaction.followup.send(
                tx("genshin_cog.could_not_retrieve_real_time_notes", v0=(str(e))),
                ephemeral=True,
            )
