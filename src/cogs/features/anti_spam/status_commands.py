"""/anti_spam status, the timeout length and the old prefix commands."""

from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from src.cogs.features.anti_spam.group import anti_spam_group
from src.services.anti_spam import action_name
from src.services.anti_spam import VALID_ACTIONS
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class StatusCommands:
    """The status page, the timeout length and the old prefix commands."""

    @anti_spam_group.command(
        name="status", description="Show the full spam protection status"
    )
    @localized("interaction")
    async def status_cmd(self, interaction: discord.Interaction) -> None:
        """Show the full anti-raid settings."""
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
        s = self.manager.get_settings(interaction.guild_id)

        main_status = (
            tx("anti_spam.enabled") if s["enabled"] else tx("anti_spam.disabled")
        )
        lockdown = (
            tx("anti_spam.active")
            if self.manager.is_lockdown(interaction.guild_id)
            else tx("anti_spam.normal")
        )

        embed = discord.Embed(
            title=tx("anti_spam.status_spam_protection"),
            description=tx(
                "anti_spam.system_lockdown", v0=(main_status), v1=(lockdown)
            ),
            color=discord.Color.from_rgb(52, 152, 219),
        )

        # Flood
        embed.add_field(
            name=tx("anti_spam.message_flood"),
            value=tx(
                "anti_spam.messages_s",
                v0=(s["flood_messages"]),
                v1=(s["flood_window"]),
                v2=(action_name(s["flood_action"])),
            ),
            inline=True,
        )

        # Duplicates
        dup_st = tx("anti_spam.on") if s["duplicate_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.duplicate_content", v0=(dup_st)),
            value=tx(
                "anti_spam.times_s",
                v0=(s["duplicate_count"]),
                v1=(s["duplicate_window"]),
                v2=(action_name(s["duplicate_action"])),
            ),
            inline=True,
        )

        # Mentions
        men_st = tx("anti_spam.on") if s["mention_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.mention_spam", v0=(men_st)),
            value=tx(
                "anti_spam.per_message",
                v0=(s["mention_limit"]),
                v1=(action_name(s["mention_action"])),
            ),
            inline=True,
        )

        # Links
        link_st = tx("anti_spam.on") if s["link_enabled"] else tx("anti_spam.off")
        inv = tx("anti_spam.yes") if s["invite_auto_delete"] else tx("anti_spam.no")
        embed.add_field(
            name=tx("anti_spam.link_spam", v0=(link_st)),
            value=tx(
                "anti_spam.links_s_delete_invites",
                v0=(s["link_limit"]),
                v1=(s["link_window"]),
                v2=(action_name(s["link_action"])),
                v3=(inv),
            ),
            inline=True,
        )

        # Emoji
        emo_st = tx("anti_spam.on") if s["emoji_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.emoji_spam", v0=(emo_st)),
            value=tx(
                "anti_spam.per_message",
                v0=(s["emoji_limit"]),
                v1=(action_name(s["emoji_action"])),
            ),
            inline=True,
        )

        # Line breaks
        nl_st = tx("anti_spam.on") if s["newline_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.line_break_spam", v0=(nl_st)),
            value=tx(
                "anti_spam.lines_per_message",
                v0=(s["newline_limit"]),
                v1=(action_name(s["newline_action"])),
            ),
            inline=True,
        )

        # Raid
        raid_st = tx("anti_spam.on") if s["raid_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.raid_detection", v0=(raid_st)),
            value=tx(
                "anti_spam.members_s",
                v0=(s["raid_joins"]),
                v1=(s["raid_window"]),
                v2=(action_name(s["raid_action"])),
            ),
            inline=True,
        )

        # Cross-channel and multi-account
        sim_st = tx("anti_spam.on") if s["similar_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.similar_status", v0=(sim_st)),
            value=tx(
                "anti_spam.similar_status_value",
                v0=(s["similar_channels"]),
                v1=(s["similar_users"]),
                v2=(s["similar_window"]),
                v3=(action_name(s["similar_action"])),
            ),
            inline=True,
        )

        # Attachments
        att_st = tx("anti_spam.on") if s["attachment_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.attachment_status", v0=(att_st)),
            value=tx(
                "anti_spam.times_s",
                v0=(s["attachment_limit"]),
                v1=(s["attachment_window"]),
                v2=(action_name(s["attachment_action"])),
            ),
            inline=True,
        )

        # Malicious links
        ph_st = tx("anti_spam.on") if s["phishing_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.phishing_status", v0=(ph_st)),
            value=tx(
                "anti_spam.phishing_status_value",
                v0=(action_name(s["phishing_action"])),
                v1=(len(s["allowed_domains"])),
                v2=(len(s["blocked_domains"])),
            ),
            inline=True,
        )

        # New accounts and during a raid
        embed.add_field(
            name=tx("anti_spam.young_accounts"),
            value=tx(
                "anti_spam.young_status_value",
                v0=(
                    tx("anti_spam.younger_than_hours", v0=(s["new_account_hours"]))
                    if s["new_account_hours"]
                    else tx("anti_spam.off")
                ),
                v1=(action_name(s["new_account_action"])),
                v2=(s["raid_age_days"]),
                v3=(
                    tx("anti_spam.after_minutes", v0=(s["raid_lift_minutes"]))
                    if s["raid_lift_minutes"]
                    else tx("anti_spam.by_hand")
                ),
            ),
            inline=True,
        )

        # Anti-nuke
        nuke_st = tx("anti_spam.on") if s["nuke_enabled"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.nuke_status", v0=(nuke_st)),
            value=tx(
                "anti_spam.nuke_status_value",
                v0=(s["nuke_limit"]),
                v1=(s["nuke_window"]),
                v2=(action_name(s["nuke_action"])),
                v3=(len(s["nuke_trusted"])),
            ),
            inline=True,
        )

        # Automatic escalation
        esc_st = tx("anti_spam.on") if s["auto_escalate"] else tx("anti_spam.off")
        embed.add_field(
            name=tx("anti_spam.automatic_escalation", v0=(esc_st)),
            value=tx(
                "anti_spam.times_s_271f02",
                v0=(s["escalate_strikes"]),
                v1=(s["escalate_window"]),
            ),
            inline=True,
        )

        # Whitelist
        roles = [f"<@&{r}>" for r in s["whitelisted_roles"]] or [tx("audit_log.none")]
        channels = [f"<#{c}>" for c in s["whitelisted_channels"]] or [
            tx("audit_log.none")
        ]
        embed.add_field(
            name=tx("settings.allowlist"),
            value=tx(
                "anti_spam.roles_channels",
                v0=(", ".join(roles)),
                v1=(", ".join(channels)),
            ),
            inline=False,
        )

        embed.set_footer(
            text=tx(
                "anti_spam.mute_duration_s_message_deletion_on",
                v0=(s["mute_duration"]),
                v1=(s["ban_delete_days"]),
            )
        )

        await interaction.followup.send(embed=embed)

    @anti_spam_group.command(name="mute_duration", description="Set the timeout length")
    @app_commands.describe(seconds="Timeout in seconds (default 3600 = 1 hour)")
    @localized("interaction")
    async def mute_duration_cmd(
        self, interaction: discord.Interaction, seconds: int = 3600
    ) -> None:
        """Set the timeout length."""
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
        sec = max(60, min(seconds, 2419200))  # 60s ~ 28d
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {"mute_duration": sec},
        )
        embed = discord.Embed(
            title=tx("anti_spam.settings_mute_duration_updated"),
            description=tx(
                "anti_spam.mute_duration_seconds_h_m",
                v0=(sec),
                v1=(sec // 3600),
                v2=((sec % 3600) // 60),
            ),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        await interaction.followup.send(embed=embed)

    # ── Old commands kept for compatibility ───────────────────────────

    @commands.hybrid_command(
        name="anti_spam_set", description="Quick spam protection setup (legacy)"
    )
    @commands.has_permissions(administrator=True)
    @localized("ctx")
    async def anti_spam_set_legacy(
        self,
        ctx: commands.Context[Any],
        enabled: bool = True,
        messages_per_window: int = 10,
        window_seconds: int = 10,
        action: str = "mute",
    ) -> None:
        """The old settings command, kept for compatibility."""
        if action not in VALID_ACTIONS:
            await ctx.send(
                tx(
                    "anti_spam.failed_invalid_action_available_actions",
                    v0=(", ".join(VALID_ACTIONS)),
                ),
                ephemeral=True,
            )
            return

        await run_storage(
            self.manager.update_settings,
            ctx.guild.id,
            {
                "enabled": enabled,
                "flood_messages": max(1, messages_per_window),
                "flood_window": max(1, window_seconds),
                "flood_action": action,
            },
        )

        status = tx("anti_spam.enabled") if enabled else tx("anti_spam.disabled")
        embed = discord.Embed(
            title=tx("anti_spam.settings_spam_protection", v0=(status)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.add_field(
            name=tx("anti_spam.time_window"),
            value=tx("audit_log.seconds", v0=(window_seconds)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.message_limit_7e55ac"),
            value=tx("anti_spam.messages", v0=(messages_per_window)),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"), value=action_name(action, action), inline=True
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="anti_spam_status", description="Show spam protection status (legacy)"
    )
    @commands.has_permissions(administrator=True)
    @localized("ctx")
    async def anti_spam_status_legacy(self, ctx: commands.Context[Any]) -> None:
        """The old status command, kept for compatibility."""
        s = self.manager.get_settings(ctx.guild.id)
        status = tx("anti_spam.enabled") if s["enabled"] else tx("anti_spam.disabled")

        embed = discord.Embed(
            title=tx("anti_spam.info_spam_protection_status"),
            description=tx("anti_spam.use_anti_spam_status_to_view"),
            color=discord.Color.from_rgb(52, 152, 219),
        )
        embed.add_field(name=tx("blacklist.status"), value=status, inline=True)
        embed.add_field(
            name=tx("settings.flood_detection"),
            value=tx(
                "anti_spam.messages_s_0c1e04",
                v0=(s["flood_messages"]),
                v1=(s["flood_window"]),
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("anti_spam.action"),
            value=action_name(s["flood_action"], s["flood_action"]),
            inline=True,
        )
        await ctx.send(embed=embed)
