"""/auto_role: roles given to members when they join."""

import discord
from discord import app_commands

from src.cogs.features.management.groups import auto_role
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class AutoRoleCommands:
    """Automatic roles."""

    @auto_role.command(name="setup", description="Add an automatic role rule")
    @app_commands.describe(
        role="The role new members get",
        delay="Delay before giving it, in seconds",
        min_members="Minimum member count",
        require_verification="Require verification",
    )
    @localized("interaction")
    async def auto_role_setup(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        delay: int = 0,
        min_members: int = 0,
        require_verification: bool = False,
    ) -> None:
        await interaction.response.defer(thinking=True, ephemeral=True)
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.followup.send(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.followup.send(
                tx("management.failed_the_manage_roles_permission_is"),
                ephemeral=True,
            )
            return

        if role.is_default():
            await interaction.followup.send(
                tx("management.failed_the_everyone_role_cannot_be_9e2c5a"),
                ephemeral=True,
            )
            return

        if role.managed:
            await interaction.followup.send(
                tx("management.failed_managed_roles_cannot_be_used"),
                ephemeral=True,
            )
            return

        if role.position >= interaction.user.top_role.position:
            await interaction.followup.send(
                tx("management.failed_roles_at_or_above_the_7790b2"),
                ephemeral=True,
            )
            return

        guild_id = str(interaction.guild.id)

        role_config = {
            "role_id": role.id,
            "delay": delay,
            "min_members": min_members,
            "require_verification": require_verification,
        }

        await run_storage(self.service.add_auto_role, guild_id, role_config)

        embed = discord.Embed(
            title=tx("management.success_automatic_role_saved"),
            description=tx(
                "management.role_will_be_assigned_to_new", v0=(role.mention)
            ),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("management.delay"),
            value=tx("audit_log.seconds", v0=(delay)),
            inline=True,
        )
        embed.add_field(
            name=tx("management.minimum_members"), value=str(min_members), inline=True
        )
        embed.add_field(
            name=tx("management.verification_required"),
            value=tx("anti_spam.yes") if require_verification else tx("anti_spam.no"),
            inline=True,
        )

        await interaction.followup.send(embed=embed, ephemeral=True)

    @auto_role.command(name="list", description="List automatic role rules")
    @localized("interaction")
    async def auto_role_list(self, interaction: discord.Interaction) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        guild_id = str(interaction.guild.id)

        auto_roles = self.service.get_auto_roles(guild_id)
        if not auto_roles:
            await interaction.response.send_message(
                tx("management.failed_no_automatic_role_rules_are"), ephemeral=True
            )
            return

        embed = discord.Embed(
            title=tx("management.automatic_roles_rules"),
            color=discord.Color.from_rgb(52, 152, 219),
        )

        for i, role_config in enumerate(auto_roles, 1):
            role = interaction.guild.get_role(role_config["role_id"])
            role_name = (
                role.name
                if role
                else tx("management.deleted_role", v0=(role_config["role_id"]))
            )

            rules = []
            if role_config.get("delay", 0) > 0:
                rules.append(tx("management.delay_seconds", v0=(role_config["delay"])))
            if role_config.get("min_members", 0) > 0:
                rules.append(
                    tx(
                        "management.minimum_members_1e794c",
                        v0=(role_config["min_members"]),
                    )
                )
            if role_config.get("require_verification", False):
                rules.append(tx("management.verification_required_686d9b"))

            rule_text = (
                " | ".join(rules) if rules else tx("management.assigned_immediately")
            )
            embed.add_field(
                name=tx("management.rule", v0=(i), v1=(role_name)),
                value=rule_text,
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @auto_role.command(name="remove", description="Remove an automatic role rule")
    @app_commands.describe(rule_index="Rule number")
    @localized("interaction")
    async def auto_role_remove(
        self, interaction: discord.Interaction, rule_index: int
    ) -> None:
        await interaction.response.defer(thinking=True, ephemeral=True)
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.followup.send(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_roles:
            await interaction.followup.send(
                tx("management.failed_the_manage_roles_permission_is"),
                ephemeral=True,
            )
            return

        guild_id = str(interaction.guild.id)

        removed_role = await run_storage(
            self.service.remove_auto_role, guild_id, rule_index
        )
        if removed_role is None:
            await interaction.followup.send(
                tx("management.failed_invalid_rule_number"), ephemeral=True
            )
            return

        role = interaction.guild.get_role(removed_role["role_id"])
        role_name = (
            role.name
            if role
            else tx("management.deleted_role", v0=(removed_role["role_id"]))
        )

        await interaction.followup.send(
            tx("management.success_removed_automatic_role_rule", v0=(role_name)),
            ephemeral=True,
        )
