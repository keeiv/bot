"""/anti_spam commands that switch detections on and set their thresholds."""

import discord
from discord import app_commands

from src.cogs.features.anti_spam.constants import GREEN
from src.cogs.features.anti_spam.group import anti_spam_group
from src.services.anti_spam import action_name
from src.services.anti_spam import VALID_ACTIONS
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class ThresholdCommands:
    """Detection switches and thresholds."""

    @anti_spam_group.command(name="setup", description="Turn spam protection on or off")
    @app_commands.describe(enabled="Whether spam protection is on")
    @localized("interaction")
    async def setup_cmd(
        self, interaction: discord.Interaction, enabled: bool = True
    ) -> None:
        """Quick enable or disable."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings, interaction.guild_id, {"enabled": enabled}
        )
        status = tx("anti_spam.enabled") if enabled else tx("anti_spam.disabled")
        embed = discord.Embed(
            title=tx("anti_spam.settings_spam_protection", v0=(status)),
            color=(
                discord.Color.from_rgb(46, 204, 113)
                if enabled
                else discord.Color.from_rgb(231, 76, 60)
            ),
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(name="flood", description="Set up message flood detection")
    @app_commands.describe(
        messages="Most messages allowed in the time window",
        window="Time window in seconds",
        action="What to do (warn/delete/mute/kick/ban)",
    )
    @localized("interaction")
    async def flood_cmd(
        self,
        interaction: discord.Interaction,
        messages: int = 10,
        window: int = 10,
        action: str = "mute",
    ) -> None:
        """Set up flood detection."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in VALID_ACTIONS:
            await interaction.response.send_message(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "flood_messages": max(1, messages),
                "flood_window": max(1, window),
                "flood_action": action,
            },
        )
        embed = discord.Embed(
            title=tx("anti_spam.settings_flood_detection_updated"),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.message_limit"),
            value=tx("anti_spam.messages", v0=(messages)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.time_window"),
            value=tx("audit_log.seconds", v0=(window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(
        name="duplicate", description="Set up repeated content detection"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        count="How many repeats trigger it",
        window="Time window in seconds",
        action="What to do",
    )
    @localized("interaction")
    async def duplicate_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        count: int = 4,
        window: int = 30,
        action: str = "delete",
    ) -> None:
        """Set up duplicate detection."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in VALID_ACTIONS:
            await interaction.response.send_message(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "duplicate_enabled": enabled,
                "duplicate_count": max(2, count),
                "duplicate_window": max(5, window),
                "duplicate_action": action,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        embed = discord.Embed(
            title=tx("anti_spam.settings_duplicate_detection", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.trigger_count"),
            value=tx("anti_spam.times", v0=(count)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.time_window"),
            value=tx("audit_log.seconds", v0=(window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(
        name="mention", description="Set up mass mention detection"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        limit="Most mentions allowed in one message",
        action="What to do",
    )
    @localized("interaction")
    async def mention_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        limit: int = 8,
        action: str = "mute",
    ) -> None:
        """Set up mention detection."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in VALID_ACTIONS:
            await interaction.response.send_message(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "mention_enabled": enabled,
                "mention_limit": max(1, limit),
                "mention_action": action,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        embed = discord.Embed(
            title=tx("anti_spam.settings_mention_detection", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.mention_limit"),
            value=tx("anti_spam.items", v0=(limit)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(
        name="link", description="Set up link and invite detection"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        limit="Most links allowed in the time window",
        window="Time window in seconds",
        action="What to do",
        invite_auto_delete="Delete invite links automatically",
    )
    @localized("interaction")
    async def link_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        limit: int = 5,
        window: int = 15,
        action: str = "delete",
        invite_auto_delete: bool = True,
    ) -> None:
        """Set up link detection."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in VALID_ACTIONS:
            await interaction.response.send_message(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "link_enabled": enabled,
                "link_limit": max(1, limit),
                "link_window": max(5, window),
                "link_action": action,
                "invite_auto_delete": invite_auto_delete,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        embed = discord.Embed(
            title=tx("anti_spam.settings_link_detection", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.link_limit"),
            value=tx("anti_spam.items", v0=(limit)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.time_window"),
            value=tx("audit_log.seconds", v0=(window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        embed.add_field(
            name=tx("anti_spam.automatically_delete_invites"),
            value=tx("anti_spam.yes") if invite_auto_delete else tx("anti_spam.no"),
            inline=True,
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(name="raid", description="Set up raid detection")
    @app_commands.describe(
        enabled="Whether it is on",
        joins="How many joins trigger it",
        window="Time window in seconds",
        action="What to do (lockdown recommended)",
        auto_lift_minutes="Lift the lockdown by itself after this many minutes (0 = by hand)",
        young_days="During a raid, accounts younger than this many days are removed (0 = everyone)",
    )
    @localized("interaction")
    async def raid_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        joins: int = 10,
        window: int = 30,
        action: str = "lockdown",
        auto_lift_minutes: int = 30,
        young_days: int = 7,
    ) -> None:
        """Set up raid detection."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if action not in VALID_ACTIONS and action != "lockdown":
            await interaction.response.send_message(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "raid_enabled": enabled,
                "raid_joins": max(3, joins),
                "raid_window": max(10, window),
                "raid_action": action,
                "raid_lift_minutes": max(0, min(auto_lift_minutes, 1440)),
                "raid_age_days": max(0, min(young_days, 365)),
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        embed = discord.Embed(
            title=tx("anti_spam.settings_raid_detection", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.join_threshold"),
            value=tx("anti_spam.members", v0=(joins)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.auto_lift"),
            value=(
                tx("anti_spam.after_minutes", v0=(auto_lift_minutes))
                if auto_lift_minutes > 0
                else tx("anti_spam.by_hand")
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.young_accounts"),
            value=tx("anti_spam.younger_than_days", v0=(max(0, young_days))),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.time_window"),
            value=tx("audit_log.seconds", v0=(window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(
        name="escalation", description="Set up escalating penalties"
    )
    @app_commands.describe(
        enabled="Whether penalties escalate",
        strikes="Violations before escalating",
        window="How long violations are remembered, in seconds",
    )
    @localized("interaction")
    async def escalation_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        strikes: int = 3,
        window: int = 600,
    ) -> None:
        """Set up automatic escalation."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "auto_escalate": enabled,
                "escalate_strikes": max(2, strikes),
                "escalate_window": max(60, window),
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        embed = discord.Embed(
            title=tx("anti_spam.settings_automatic_escalation", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.escalation_threshold"),
            value=tx("anti_spam.violations", v0=(strikes)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.tracking_window"),
            value=tx("audit_log.seconds", v0=(window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.how_it_works"),
            value=tx("anti_spam.reaching_the_violation_threshold_within_the"),
            inline=False,
        )
        await interaction.followup.send(embed=embed)

    async def _outside_guild(self, interaction: discord.Interaction) -> bool:
        """Answer and return True when the command was not used in a server."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return True
        return False

    async def _not_owner(self, interaction: discord.Interaction) -> bool:
        """Anti-nuke settings are the owner's: an admin could otherwise switch it off and nuke."""
        if await self._outside_guild(interaction):
            return True
        if interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message(
                tx("anti_spam.failed_owner_only"), ephemeral=True
            )
            return True
        return False

    async def _bad_action(
        self, interaction: discord.Interaction, action: str, allowed: list[str]
    ) -> bool:
        if action in allowed:
            return False
        await interaction.response.send_message(
            tx(
                "anti_spam.failed_invalid_action_available_actions",
                v0=(", ".join(allowed)),
            ),
            ephemeral=True,
        )
        return True

    async def _saved(
        self,
        interaction: discord.Interaction,
        title: str,
        fields: list[tuple[str, str]],
    ) -> None:
        embed = discord.Embed(title=title, color=GREEN)
        for name, value in fields:
            embed.add_field(name=name, value=value, inline=True)
        await interaction.followup.send(embed=embed)
