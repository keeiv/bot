"""/anti_spam commands for anti-nuke, the allow list and lifting a lockdown."""

import discord
from discord import app_commands

from src.cogs.features.anti_spam.constants import GREEN
from src.cogs.features.anti_spam.group import anti_spam_group
from src.services.anti_spam import action_name
from src.services.anti_spam import NUKE_ACTIONS
from src.services.anti_spam import NUKE_STRIP
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class GuardCommands:
    """Anti-nuke, the allow list and lifting a lockdown."""

    @anti_spam_group.command(
        name="nuke", description="Set up anti-nuke (server owner only)"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        limit="Dangerous actions by one member before it triggers",
        window="Time window in seconds",
        action="strip (take their roles), kick or ban",
    )
    @localized("interaction")
    async def nuke_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        limit: int = 5,
        window: int = 30,
        action: str = NUKE_STRIP,
    ) -> None:
        """Set up anti-nuke (server owner only)."""
        if await self._not_owner(interaction) or await self._bad_action(
            interaction, action, NUKE_ACTIONS
        ):
            return
        await interaction.response.defer()
        limit, window = max(2, min(limit, 50)), max(5, min(window, 600))
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "nuke_enabled": enabled,
                "nuke_limit": limit,
                "nuke_window": window,
                "nuke_action": action,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        await self._saved(
            interaction,
            tx("anti_spam.settings_nuke", v0=(status)),
            [
                (tx("anti_spam.nuke_threshold"), tx("anti_spam.times", v0=(limit))),
                (tx("anti_spam.time_window"), tx("audit_log.seconds", v0=(window))),
                (tx("anti_spam.action"), action_name(action, action)),
            ],
        )

    @anti_spam_group.command(
        name="nuke_trust",
        description="Let a member or bot skip anti-nuke (server owner only)",
    )
    @app_commands.describe(action="add or remove", user="The member or bot")
    @localized("interaction")
    async def nuke_trust_cmd(
        self, interaction: discord.Interaction, action: str, user: discord.User
    ) -> None:
        """Manage the anti-nuke trusted list (server owner only)."""
        if await self._not_owner(interaction):
            return
        if action not in ("add", "remove"):
            await interaction.response.send_message(
                tx("anti_spam.failed_action_must_be_add_or"), ephemeral=True
            )
            return
        await interaction.response.defer()
        changed = await run_storage(
            self.manager.update_list,
            interaction.guild_id,
            "nuke_trusted",
            action,
            user.id,
        )
        if not changed:
            await interaction.followup.send(
                tx("anti_spam.info_no_changes"), ephemeral=True
            )
            return
        verb = tx("anti_spam.added") if action == "add" else tx("anti_spam.removed")
        await self._saved(
            interaction,
            tx("anti_spam.settings_nuke_trust_updated"),
            [(tx("anti_spam.nuke_trusted"), f"{verb} {user.mention}")],
        )

    @anti_spam_group.command(
        name="nuke_restore",
        description="Give back the roles anti-nuke took (server owner only)",
    )
    @app_commands.describe(member="The member whose roles were taken")
    @localized("interaction")
    async def nuke_restore_cmd(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        """Give back the roles anti-nuke took (server owner only)."""
        if await self._not_owner(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        role_ids = await run_storage(self.manager.get_strip, guild.id, member.id)
        if not role_ids:
            await interaction.followup.send(
                tx("anti_spam.info_nothing_to_restore"), ephemeral=True
            )
            return
        roles = [
            role
            for role_id in role_ids
            if (role := guild.get_role(role_id)) is not None
            and role < guild.me.top_role
        ]
        try:
            if roles:
                await member.add_roles(
                    *roles, reason=tx("anti_spam.nuke_restore_reason")
                )
        except discord.HTTPException:
            await interaction.followup.send(
                tx("anti_spam.bot_lacks_permission"), ephemeral=True
            )
            return
        await run_storage(self.manager.save_strip, guild.id, member.id, [])
        await interaction.followup.send(
            tx(
                "anti_spam.success_roles_restored",
                v0=(member.mention),
                v1=(len(roles)),
                v2=(len(role_ids) - len(roles)),
            ),
            ephemeral=True,
        )

    @anti_spam_group.command(name="whitelist", description="Manage the allow list")
    @app_commands.describe(
        action="add or remove",
        role="The role to add or remove",
        channel="The channel to add or remove",
    )
    @localized("interaction")
    async def whitelist_cmd(
        self,
        interaction: discord.Interaction,
        action: str,
        role: discord.Role | None = None,
        channel: discord.TextChannel | None = None,
    ) -> None:
        """Manage the whitelist."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in ("add", "remove"):
            await interaction.response.send_message(
                tx("anti_spam.failed_action_must_be_add_or"), ephemeral=True
            )
            return
        if not role and not channel:
            await interaction.response.send_message(
                tx("anti_spam.failed_specify_a_role_or_channel"), ephemeral=True
            )
            return

        await interaction.response.defer()
        changed = await run_storage(
            self.manager.update_whitelist,
            interaction.guild_id,
            action,
            role.id if role else None,
            channel.id if channel else None,
        )
        verb = tx("anti_spam.added") if action == "add" else tx("anti_spam.removed")
        changes = []
        if "roles" in changed:
            changes.append(tx("anti_spam.role_allowlist", v0=(verb), v1=(role.mention)))
        if "channels" in changed:
            changes.append(
                tx("anti_spam.channel_allowlist", v0=(verb), v1=(channel.mention))
            )

        if not changes:
            await interaction.followup.send(
                tx("anti_spam.info_no_changes"), ephemeral=True
            )
            return

        embed = discord.Embed(
            title=tx("anti_spam.settings_allowlist_updated"),
            description="\n".join(changes),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(name="lockdown_off", description="Lift a lockdown")
    @localized("interaction")
    async def lockdown_off_cmd(self, interaction: discord.Interaction) -> None:
        """Lift the lockdown by hand."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        locked = self.manager.is_lockdown(interaction.guild_id)
        if not locked and not self.manager.raid_active(interaction.guild_id):
            await interaction.response.send_message(
                tx("anti_spam.info_lockdown_is_not_active"), ephemeral=True
            )
            return

        await interaction.response.defer()
        if not locked:
            # A raid set to kick or ban locks nothing, yet it can run on with no end.
            self.manager.end_raid(interaction.guild_id)
            await interaction.followup.send(
                embed=discord.Embed(
                    title=tx("anti_spam.success_raid_mode_ended"), color=GREEN
                )
            )
            await self._send_log(
                interaction.guild_id,
                discord.Embed(
                    title=tx("anti_spam.success_raid_mode_ended"),
                    description=tx(
                        "anti_spam.lifted_by", v0=(interaction.user.mention)
                    ),
                    color=GREEN,
                ),
            )
            return
        left = await self._deactivate_lockdown(interaction.guild)
        if left:
            await interaction.followup.send(embed=self._still_locked(left))
            await self._send_log(interaction.guild_id, self._still_locked(left))
            return

        embed = discord.Embed(
            title=tx("anti_spam.success_lockdown_lifted"),
            description=tx("anti_spam.channel_sending_permissions_have_been_restored"),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        await interaction.followup.send(embed=embed)

        await self._send_log(
            interaction.guild_id,
            discord.Embed(
                title=tx("anti_spam.spam_protection_lockdown_manually_lifted"),
                description=tx("anti_spam.lifted_by", v0=(interaction.user.mention)),
                color=discord.Color.from_rgb(46, 204, 113),
            ),
        )
