"""/mhy commands for binding an account and for daily check-in."""

from datetime import datetime

import discord
from discord import app_commands

from src.cogs.features.genshin_cog.constants import TZ_OFFSET
from src.cogs.features.genshin_cog.groups import mhy_group
from src.cogs.features.genshin_cog.views import CookieBindModal
from src.cogs.features.genshin_cog.views import TutorialView
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class AccountCommands:
    """Binding, the tutorial, status and check-in."""

    @mhy_group.command(
        name="bind",
        description="Link your HoYoLAB / Miyoushe cookie securely (opens a form)",
    )
    @app_commands.describe(region="Your region: Global (HoYoLAB) or China (Miyoushe)")
    @app_commands.choices(
        region=[
            app_commands.Choice(name="Global (HoYoLAB)", value="global"),
            app_commands.Choice(name="China (Miyoushe)", value="cn"),
        ]
    )
    @localized("interaction")
    async def mhy_bind(self, interaction: discord.Interaction, region: str) -> None:
        modal = CookieBindModal(self.service, self, region)
        await interaction.response.send_modal(modal)

    @mhy_group.command(
        name="tutorial", description="How to get your HoYoLAB / Miyoushe cookie"
    )
    @localized("interaction")
    async def mhy_tutorial(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        embed = discord.Embed(
            title=tx("genshin_cog.miyoushe_hoyolab_cookie_guide"),
            description=(tx("genshin_cog.account_cookies_are_required_for_automatic")),
            color=discord.Color.from_rgb(155, 89, 182),
            timestamp=datetime.now(TZ_OFFSET),
        )

        embed.set_footer(
            text=tx("genshin_cog.cookies_are_encrypted_before_storage_keep")
        )
        view = TutorialView(self)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @mhy_group.command(
        name="unbind",
        description="Unlink your HoYoLAB / Miyoushe account and delete the cookie",
    )
    @localized("interaction")
    async def mhy_unbind(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        success = await run_storage(self.service.unbind_account, interaction.user.id)
        if success:
            interaction.client.dispatch("mhy_unbound", interaction.user.id)
            await interaction.followup.send(
                tx("genshin_cog.account_unlinked_the_stored_encrypted_cookies"),
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                tx("genshin_cog.no_hoyolab_miyoushe_account_is_linked"), ephemeral=True
            )

    @mhy_group.command(
        name="status", description="Show your linked account and settings"
    )
    @localized("interaction")
    async def mhy_status(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        user_data = self.service.get_bound_user(interaction.user.id)
        if not user_data:
            await interaction.followup.send(
                tx("genshin_cog.no_hoyolab_miyoushe_account_is_linked_3c194c"),
                ephemeral=True,
            )
            return

        region_display = (
            tx("genshin_cog.china_miyoushe")
            if user_data.get("region") == "cn"
            else tx("genshin_cog.global_hoyolab")
        )
        auto_signin_display = (
            tx("genshin_cog.enabled")
            if user_data.get("auto_sign_in", True)
            else tx("genshin_cog.disabled")
        )

        embed = discord.Embed(
            title=tx("genshin_cog.hoyolab_miyoushe_linking_status"),
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("genshin_cog.account_region"), value=region_display, inline=True
        )
        embed.add_field(
            name=tx("genshin_cog.automatic_check_in"),
            value=auto_signin_display,
            inline=True,
        )

        accounts = user_data.get("game_accounts", [])
        if accounts:
            accounts_lines = []
            for acc in accounts:
                game_name = self._get_game_display_name(
                    self.service.map_game_biz_to_str(acc["game_biz"])
                )
                accounts_lines.append(
                    f"• **{game_name}** - {acc['nickname']} (UID: `{acc['uid']}`) [Lv.{acc['level']} - {acc['server_name']}]"
                )
            embed.add_field(
                name=tx("genshin_cog.linked_game_accounts"),
                value="\n".join(accounts_lines),
                inline=False,
            )
        else:
            embed.add_field(
                name=tx("genshin_cog.linked_game_accounts"),
                value=tx("genshin_cog.no_linked_characters"),
                inline=False,
            )

        await interaction.followup.send(embed=embed, ephemeral=True)

    @mhy_group.command(
        name="toggle_autosignin", description="Turn daily auto check-in on or off"
    )
    @app_commands.describe(enable="Whether to check in automatically every day")
    @localized("interaction")
    async def mhy_toggle_autosignin(
        self, interaction: discord.Interaction, enable: bool
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        success = await run_storage(
            self.service.toggle_auto_sign_in, interaction.user.id, enable
        )
        if success:
            status = (
                tx("settings.enabled_0ae5c7") if enable else tx("settings.disabled")
            )
            await interaction.followup.send(
                tx("genshin_cog.automatic_daily_check_in", v0=(status)), ephemeral=True
            )
        else:
            await interaction.followup.send(
                tx("genshin_cog.settings_could_not_be_saved_check"), ephemeral=True
            )

    @mhy_group.command(
        name="checkin", description="Check in to all your games for today now"
    )
    @localized("interaction")
    async def mhy_checkin(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        try:
            results = await self.service.claim_daily_signin_for_user(
                interaction.user.id
            )

            embed = discord.Embed(
                title=tx("genshin_cog.daily_check_in_results"),
                color=discord.Color.from_rgb(46, 204, 113),
                timestamp=datetime.now(TZ_OFFSET),
            )

            if not results:
                embed.description = tx(
                    "genshin_cog.no_characters_supporting_check_in_were"
                )
            else:
                lines = []
                for res in results:
                    game_name = self._get_game_display_name(res["game"])
                    status_emoji = "" if res["success"] else ""
                    lines.append(
                        f"{status_emoji} **{game_name}** ({res['nickname']}): {res['message']}"
                    )
                embed.description = "\n".join(lines)

            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            await interaction.followup.send(
                tx("genshin_cog.check_in_failed", v0=(str(e))), ephemeral=True
            )
