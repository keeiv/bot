"""The cookie form and the tutorial shown when binding a HoYoLAB account."""

from typing import Any, TYPE_CHECKING

import discord

from src.services.genshin_service import GenshinService
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.localized_ui import LocalizedModal
from src.utils.localized_ui import LocalizedView

if TYPE_CHECKING:
    from src.cogs.features.genshin_cog import GenshinCog


class CookieBindModal(LocalizedModal):
    """Pop-up form for entering each cookie field safely."""

    def __init__(
        self, service: "GenshinService", cog: "GenshinCog", region: str
    ) -> None:
        title = (
            tx("genshin_cog.link_a_miyoushe_china_account")
            if region == "cn"
            else tx("genshin_cog.link_a_hoyolab_global_account")
        )
        super().__init__(title=title)
        self.service = service
        self.cog = cog
        self.region = region

        # The fields depend on the region
        if region == "cn":
            self.ltoken = discord.ui.TextInput[Any](
                label="ltoken",
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_ltoken_value_a_long"),
                required=True,
            )
            self.ltuid = discord.ui.TextInput[Any](
                label="ltuid",
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_ltuid_value_the_numeric"),
                required=True,
            )
            self.cookie_token = discord.ui.TextInput[Any](
                label=tx("genshin_cog.cookie_token_optional_needed_for_gift"),
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_cookie_token_value"),
                required=False,
            )
            self.add_item(self.ltoken)
            self.add_item(self.ltuid)
            self.add_item(self.cookie_token)
        else:
            self.ltoken_v2 = discord.ui.TextInput[Any](
                label="ltoken_v2",
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_ltoken_v2_value_a"),
                required=True,
            )
            self.ltuid_v2 = discord.ui.TextInput[Any](
                label="ltuid_v2",
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_ltuid_v2_value_the"),
                required=True,
            )
            self.cookie_token_v2 = discord.ui.TextInput[Any](
                label=tx("genshin_cog.cookie_token_v2_optional_needed_for"),
                style=discord.TextStyle.short,
                placeholder=tx("genshin_cog.paste_the_cookie_token_v2_value"),
                required=False,
            )
            self.add_item(self.ltoken_v2)
            self.add_item(self.ltuid_v2)
            self.add_item(self.cookie_token_v2)

    @localized("interaction")
    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        if self.region == "cn":
            ltoken_val = self.ltoken.value.strip()
            ltuid_val = self.ltuid.value.strip()
            cookie_token_val = self.cookie_token.value.strip()
            cookie_parts = [f"ltoken={ltoken_val};", f"ltuid={ltuid_val};"]
            if cookie_token_val:
                cookie_parts.append(f"cookie_token={cookie_token_val};")
                cookie_parts.append(f"account_id={ltuid_val};")
            field_names = ["ltoken", "ltuid"]
        else:
            ltoken_val = self.ltoken_v2.value.strip()
            ltuid_val = self.ltuid_v2.value.strip()
            cookie_token_val = self.cookie_token_v2.value.strip()
            cookie_parts = [f"ltoken_v2={ltoken_val};", f"ltuid_v2={ltuid_val};"]
            if cookie_token_val:
                cookie_parts.append(f"cookie_token_v2={cookie_token_val};")
                cookie_parts.append(f"account_id_v2={ltuid_val};")
            field_names = ["ltoken_v2", "ltuid_v2"]

        cookie_str = " ".join(cookie_parts)

        try:
            accounts = await self.service.bind_account(
                interaction.user.id, cookie_str, self.region
            )
            # The AI characters read the new link at once (see ai_chat).
            interaction.client.dispatch("mhy_bound", interaction.user.id)

            region_display = (
                tx("genshin_cog.china_miyoushe")
                if self.region == "cn"
                else tx("genshin_cog.global_hoyolab")
            )
            embed = discord.Embed(
                title=tx("genshin_cog.account_linked", v0=(region_display)),
                description=tx("genshin_cog.account_cookies_have_been_encrypted_and"),
                color=discord.Color.from_rgb(46, 204, 113),
            )

            for acc in accounts:
                game_name = self.cog._get_game_display_name(
                    self.service.map_game_biz_to_str(acc["game_biz"])
                )
                embed.add_field(
                    name=f" {game_name}",
                    value=tx(
                        "genshin_cog.nickname_uid_level_lv_server",
                        v0=(acc["nickname"]),
                        v1=(acc["uid"]),
                        v2=(acc["level"]),
                        v3=(acc["server_name"]),
                    ),
                    inline=True,
                )

            embed.set_footer(text=tx("genshin_cog.automatic_daily_check_in_is_enabled"))
            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            await interaction.followup.send(
                tx(
                    "genshin_cog.linking_failed_check_that_and_are",
                    v0=(str(e)),
                    v1=(field_names[0]),
                    v2=(field_names[1]),
                    v3=(
                        tx("genshin_cog.miyoushe_china")
                        if self.region == "cn"
                        else tx("genshin_cog.hoyolab_global")
                    ),
                ),
                ephemeral=True,
            )


class TutorialView(LocalizedView):
    """Buttons that show the cookie guide for the Chinese or the global server."""

    i18n = {
        "global_tutorial.label": "genshin_cog.global_hoyolab_guide",
        "cn_tutorial.label": "genshin_cog.china_miyoushe_guide",
    }

    def __init__(self, cog: "GenshinCog") -> None:
        super().__init__(timeout=180)
        self.cog = cog

    def _create_tutorial_embed(self, region: str) -> discord.Embed:
        """Build the guide embed."""
        if region == "global":
            title = tx("genshin_cog.hoyolab_global_cookie_guide")
            color = discord.Color.from_rgb(52, 152, 219)
            url = "https://www.hoyolab.com/"
            site_name = tx("genshin_cog.hoyolab_website")
        else:
            title = tx("genshin_cog.miyoushe_china_cookie_guide")
            color = discord.Color.from_rgb(46, 204, 113)
            url = "https://www.miyoushe.com/"
            site_name = tx("genshin_cog.miyoushe_website")

        embed = discord.Embed(
            title=title,
            description=(
                tx("genshin_cog.follow_these_steps_to_obtain_hoyolab")
                if region == "global"
                else tx("genshin_cog.follow_these_steps_to_obtain_miyoushe")
            ),
            color=color,
        )
        embed.add_field(
            name=tx("genshin_cog.1_sign_in_to_the_website"),
            value=tx(
                "genshin_cog.open_in_a_desktop_browser_such", v0=(site_name), v1=(url)
            ),
            inline=False,
        )
        embed.add_field(
            name=tx("genshin_cog.2_open_developer_tools"),
            value=tx("genshin_cog.press_f12_on_the_website_or"),
            inline=False,
        )
        embed.add_field(
            name=tx("genshin_cog.3_open_cookie_storage"),
            value=(
                tx("genshin_cog.in_developer_tools_open_the_application")
                if region == "global"
                else tx("genshin_cog.expand_cookies_on_the_left_and")
            ),
            inline=False,
        )

        if region == "global":
            field4_value = tx("genshin_cog.in_the_cookies_table_find_these")
            field5_value = tx("genshin_cog.in_discord_run_mhy_bind_select")
        else:
            field4_value = tx("genshin_cog.in_the_cookies_table_find_these_e39310")
            field5_value = tx("genshin_cog.in_discord_run_mhy_bind_select_2a8fb7")

        embed.add_field(
            name=tx("genshin_cog.4_copy_each_value"), value=field4_value, inline=False
        )
        embed.add_field(
            name=tx("genshin_cog.5_complete_linking_in_discord"),
            value=field5_value,
            inline=False,
        )
        embed.set_footer(text=tx("genshin_cog.cookies_are_login_credentials_do_not"))
        return embed

    @discord.ui.button(
        label=" Global (HoYoLAB) guide", style=discord.ButtonStyle.primary
    )
    @localized("interaction")
    async def global_tutorial(
        self, interaction: discord.Interaction, button: discord.ui.Button[Any]
    ) -> None:
        embed = self._create_tutorial_embed("global")
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(
        label="🇨🇳 China (Miyoushe) guide", style=discord.ButtonStyle.success
    )
    @localized("interaction")
    async def cn_tutorial(
        self, interaction: discord.Interaction, button: discord.ui.Button[Any]
    ) -> None:
        embed = self._create_tutorial_embed("cn")
        await interaction.response.edit_message(embed=embed, view=self)
