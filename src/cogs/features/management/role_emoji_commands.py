"""/role and /emoji."""

import discord
from discord import app_commands

from src.cogs.features.management.groups import emoji
from src.cogs.features.management.groups import role
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class RoleEmojiCommands:
    """Giving and taking roles, and emoji."""

    @role.command(name="assign", description="Give a member a role")
    @app_commands.describe(
        user="The member to give the role to", role="The role to give"
    )
    @localized("interaction")
    async def role_assign(
        self, interaction: discord.Interaction, user: discord.Member, role: discord.Role
    ) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.response.send_message(
                tx("management.failed_the_manage_roles_permission_is"),
                ephemeral=True,
            )
            return

        if role.is_default():
            await interaction.response.send_message(
                tx("management.failed_the_everyone_role_cannot_be"),
                ephemeral=True,
            )
            return

        if role.managed:
            await interaction.response.send_message(
                tx("management.failed_roles_managed_by_bots_or"),
                ephemeral=True,
            )
            return

        if role.position >= interaction.user.top_role.position:
            await interaction.response.send_message(
                tx("management.failed_roles_at_or_above_the"),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            await user.add_roles(role)
            await interaction.followup.send(
                tx(
                    "management.success_assigned_to",
                    v0=(role.mention),
                    v1=(user.mention),
                ),
            )
        except discord.Forbidden:
            await interaction.followup.send(
                tx("management.failed_the_bot_cannot_assign_this"),
            )

    @role.command(name="remove", description="Take a role from a member")
    @app_commands.describe(
        user="The member to take the role from", role="The role to take away"
    )
    @localized("interaction")
    async def role_remove(
        self, interaction: discord.Interaction, user: discord.Member, role: discord.Role
    ) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.response.send_message(
                tx("management.failed_the_manage_roles_permission_is"),
                ephemeral=True,
            )
            return

        if role.is_default():
            await interaction.response.send_message(
                tx("management.failed_the_everyone_role_cannot_be"),
                ephemeral=True,
            )
            return

        if role.managed:
            await interaction.response.send_message(
                tx("management.failed_roles_managed_by_bots_or"),
                ephemeral=True,
            )
            return

        if role.position >= interaction.user.top_role.position:
            await interaction.response.send_message(
                tx("management.failed_roles_at_or_above_the_5af74a"),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            await user.remove_roles(role)
            await interaction.followup.send(
                tx(
                    "management.success_removed_from",
                    v0=(user.mention),
                    v1=(role.mention),
                ),
            )
        except discord.Forbidden:
            await interaction.followup.send(
                tx("management.failed_the_bot_cannot_remove_this"),
            )

    @emoji.command(name="get", description="Get an emoji at full size")
    @app_commands.describe(emoji="The emoji")
    @localized("interaction")
    async def emoji_get(self, interaction: discord.Interaction, emoji: str) -> None:
        try:
            # Parse emoji
            if emoji.startswith("<:") and emoji.endswith(">"):
                # Custom emoji
                parts = emoji.strip("<:>").split(":")
                if len(parts) == 2:
                    emoji_id = parts[1]
                    url = f"https://cdn.discordapp.com/emojis/{emoji_id}.png"
                else:
                    await interaction.response.send_message(
                        tx("management.failed_invalid_emoji_format"), ephemeral=True
                    )
                    return
            elif emoji.startswith("<a:") and emoji.endswith(">"):
                # Animated emoji
                parts = emoji.strip("<a:>").split(":")
                if len(parts) == 2:
                    emoji_id = parts[1]
                    url = f"https://cdn.discordapp.com/emojis/{emoji_id}.gif"
                else:
                    await interaction.response.send_message(
                        tx("management.failed_invalid_emoji_format"), ephemeral=True
                    )
                    return
            else:
                await interaction.response.send_message(
                    tx("management.failed_a_custom_emoji_is_required"), ephemeral=True
                )
                return

            embed = discord.Embed(
                title=tx("management.emoji_full_size_image"),
                color=discord.Color.from_rgb(52, 152, 219),
            )
            embed.set_image(url=url)
            await interaction.response.send_message(embed=embed)

        except Exception as e:
            await interaction.response.send_message(
                tx("management.failed_could_not_retrieve_emoji", v0=(e)), ephemeral=True
            )

    @emoji.command(name="upload", description="Upload an emoji to this server")
    @app_commands.describe(name="Emoji name", image="The image to upload")
    @localized("interaction")
    async def emoji_upload(
        self, interaction: discord.Interaction, name: str, image: discord.Attachment
    ) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_emojis:
            await interaction.response.send_message(
                tx("management.failed_the_manage_expressions_permission_is"),
                ephemeral=True,
            )
            return

        if not (image.content_type or "").startswith("image/"):
            await interaction.response.send_message(
                tx("management.failed_upload_an_image_file"), ephemeral=True
            )
            return

        await interaction.response.defer()
        try:
            image_data = await image.read()
            emoji = await interaction.guild.create_custom_emoji(
                name=name,
                image=image_data,
                reason=tx("management.uploaded_by", v0=(interaction.user)),
            )
            await interaction.followup.send(
                tx("management.success_emoji_uploaded", v0=(emoji))
            )
        except discord.Forbidden:
            await interaction.followup.send(
                tx("management.failed_the_bot_cannot_upload_emoji"), ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                tx("management.failed_could_not_upload_emoji", v0=(e)), ephemeral=True
            )
