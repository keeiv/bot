"""/bot_appearance commands: name, avatar, banner and reset."""

from datetime import datetime

import discord
from discord import app_commands

from src.cogs.core.bot_appearance.constants import MAX_IMAGE_SIZE
from src.cogs.core.bot_appearance.groups import appearance_group
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.time_utils import TZ_OFFSET


class AppearanceCommands:
    """Name, avatar, banner and reset."""

    @appearance_group.command(
        name="name", description="Change the bot's nickname in this server"
    )
    @app_commands.describe(name="New nickname (leave empty to reset)")
    @localized("interaction")
    async def change_name(
        self, interaction: discord.Interaction, name: str | None = None
    ) -> None:
        """Change the bot's nickname in the server."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                tx("bot_appearance.failed_administrator_permission_is_required"),
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True)
        try:
            bot_member = interaction.guild.me
            await bot_member.edit(nick=name)

            if name:
                embed = discord.Embed(
                    title=tx("bot_appearance.success_name_changed"),
                    description=tx("bot_appearance.the_bot_s_name_in_this", v0=(name)),
                    color=discord.Color.from_rgb(46, 204, 113),
                )
            else:
                embed = discord.Embed(
                    title=tx("bot_appearance.success_name_reset"),
                    description=tx("bot_appearance.the_bot_s_name_has_been"),
                    color=discord.Color.from_rgb(46, 204, 113),
                )
            await interaction.followup.send(embed=embed)

        except discord.Forbidden:
            await interaction.followup.send(
                tx("bot_appearance.failed_the_bot_lacks_permission_to"), ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                tx("bot_appearance.failed_could_not_change_name", v0=(e)),
                ephemeral=True,
            )

    @appearance_group.command(
        name="avatar", description="Change the bot's avatar in this server (reviewed)"
    )
    @app_commands.describe(image="New avatar image (sent to the developers for review)")
    @localized("interaction")
    async def change_avatar(
        self, interaction: discord.Interaction, image: discord.Attachment
    ) -> None:
        """Change the bot's avatar in this server (needs review)."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                tx("bot_appearance.failed_administrator_permission_is_required"),
                ephemeral=True,
            )
            return

        if not image.content_type or not image.content_type.startswith("image/"):
            await interaction.response.send_message(
                tx("bot_appearance.failed_upload_a_valid_image_file"), ephemeral=True
            )
            return

        if image.size > MAX_IMAGE_SIZE:
            await interaction.response.send_message(
                tx("bot_appearance.failed_the_image_must_not_exceed"), ephemeral=True
            )
            return

        await interaction.response.defer()

        try:
            image_bytes = await image.read()
            if await self.review_with_ai(interaction, "avatar", image, image_bytes):
                return
            await self.send_approval_request(
                interaction,
                change_type="avatar",
                image_bytes=image_bytes,
                content_type=image.content_type,
                image_url=image.url,
            )

            embed = discord.Embed(
                title=tx("bot_appearance.pending_avatar_change_submitted"),
                description=tx("bot_appearance.the_avatar_change_request_has_been"),
                color=discord.Color.from_rgb(241, 196, 15),
            )
            embed.set_thumbnail(url=image.url)
            await interaction.edit_original_response(embed=embed)

        except Exception as e:
            await interaction.followup.send(
                tx("bot_appearance.failed_could_not_submit_for_review", v0=(e)),
                ephemeral=True,
            )

    @appearance_group.command(
        name="banner", description="Change the bot's banner in this server (reviewed)"
    )
    @app_commands.describe(image="New banner image (sent to the developers for review)")
    @localized("interaction")
    async def change_banner(
        self, interaction: discord.Interaction, image: discord.Attachment
    ) -> None:
        """Change the bot's banner in this server (needs review)."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                tx("bot_appearance.failed_administrator_permission_is_required"),
                ephemeral=True,
            )
            return

        if not image.content_type or not image.content_type.startswith("image/"):
            await interaction.response.send_message(
                tx("bot_appearance.failed_upload_a_valid_image_file"), ephemeral=True
            )
            return

        if image.size > MAX_IMAGE_SIZE:
            await interaction.response.send_message(
                tx("bot_appearance.failed_the_image_must_not_exceed"), ephemeral=True
            )
            return

        await interaction.response.defer()

        try:
            image_bytes = await image.read()
            if await self.review_with_ai(interaction, "banner", image, image_bytes):
                return
            await self.send_approval_request(
                interaction,
                change_type="banner",
                image_bytes=image_bytes,
                content_type=image.content_type,
                image_url=image.url,
            )

            embed = discord.Embed(
                title=tx("bot_appearance.pending_banner_change_submitted"),
                description=tx("bot_appearance.the_banner_change_request_has_been"),
                color=discord.Color.from_rgb(241, 196, 15),
            )
            embed.set_image(url=image.url)
            await interaction.edit_original_response(embed=embed)

        except Exception as e:
            await interaction.followup.send(
                tx("bot_appearance.failed_could_not_submit_for_review", v0=(e)),
                ephemeral=True,
            )

    @appearance_group.command(
        name="reset", description="Reset the bot's avatar or banner in this server"
    )
    @app_commands.describe(target="What to reset")
    @app_commands.choices(
        target=[
            app_commands.Choice(name="Avatar", value="avatar"),
            app_commands.Choice(name="Banner", value="banner"),
            app_commands.Choice(name="Avatar and banner", value="both"),
        ]
    )
    @localized("interaction")
    async def reset_appearance(
        self,
        interaction: discord.Interaction,
        target: app_commands.Choice[str],
    ) -> None:
        """Reset the bot's server avatar and banner to the global defaults."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                tx("bot_appearance.failed_administrator_permission_is_required"),
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        target_name_map = {
            "avatar": tx("bot_appearance.avatar"),
            "banner": tx("bot_appearance.banner"),
            "both": tx("bot_appearance.avatar_and_banner"),
        }
        target_name = target_name_map[target.value]

        try:
            route = discord.http.Route(
                "PATCH",
                "/guilds/{guild_id}/members/@me",
                guild_id=interaction.guild_id,
            )

            payload = {}
            if target.value in ("avatar", "both"):
                payload["avatar"] = None
            if target.value in ("banner", "both"):
                payload["banner"] = None

            await self.bot.http.request(route, json=payload)

            embed = discord.Embed(
                title=tx("bot_appearance.success_appearance_reset"),
                description=tx(
                    "bot_appearance.the_bot_s_in_this_server", v0=(target_name)
                ),
                color=discord.Color.from_rgb(46, 204, 113),
                timestamp=datetime.now(TZ_OFFSET),
            )
            embed.add_field(
                name=tx("bot_appearance.performed_by"),
                value=f"{interaction.user.mention} ({interaction.user.id})",
                inline=False,
            )
            await interaction.followup.send(embed=embed)

        except discord.Forbidden:
            await interaction.followup.send(
                tx("bot_appearance.failed_the_bot_lacks_the_required"), ephemeral=True
            )
        except discord.HTTPException as e:
            await interaction.followup.send(
                tx("bot_appearance.failed_api_request_failed", v0=(e)), ephemeral=True
            )
