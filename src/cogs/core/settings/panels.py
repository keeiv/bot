"""The pages of the settings panel, built from each feature's current settings."""

from datetime import datetime
from typing import Any

import discord

from src.cogs.core.settings.views import AntiSpamToggleView
from src.cogs.core.settings.views import TZ_OFFSET
from src.services.config_manager import get_guild_log_channel
from src.services.config_manager import get_guild_report_channel
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class Panels:
    """One embed for each page of the panel."""

    @localized("guild")
    async def build_overview_embed(self, guild: discord.Guild) -> discord.Embed:
        """Build the settings overview embed."""
        guild_id = guild.id

        embed = discord.Embed(
            title=tx("settings.settings_server_settings", v0=(guild.name)),
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now(TZ_OFFSET),
        )

        # Log channel
        log_ch = await run_storage(get_guild_log_channel, guild_id)
        log_text = f"<#{log_ch}>" if log_ch else tx("settings.not_configured")
        embed.add_field(name=tx("settings.log_channel"), value=log_text, inline=True)

        # Report channel
        report_ch = await run_storage(get_guild_report_channel, guild_id)
        report_text = f"<#{report_ch}>" if report_ch else tx("settings.not_configured")
        embed.add_field(
            name=tx("settings.report_channel"), value=report_text, inline=True
        )

        # Anti-spam
        anti_spam_status = self._get_anti_spam_status(guild_id)
        embed.add_field(
            name=tx("settings.spam_protection"), value=anti_spam_status, inline=True
        )

        # Welcome message
        welcome_status = self._get_welcome_status(guild_id)
        embed.add_field(
            name=tx("settings.welcome_messages"), value=welcome_status, inline=True
        )

        # Repository tracking
        repo_count = self._get_repo_count(guild_id)
        embed.add_field(
            name=tx("settings.repository_tracking"),
            value=tx("settings.repositories", v0=(repo_count)),
            inline=True,
        )

        # Age guard
        age_guard_status = await run_storage(self._get_age_guard_status, guild_id)
        embed.add_field(
            name=tx("settings.age_guard"), value=age_guard_status, inline=True
        )

        embed.set_footer(text=tx("settings.use_the_menu_below_to_change"))
        return embed

    def build_anti_spam_panel(self, guild_id: int) -> Any:
        """Build the anti-spam settings panel."""
        anti_spam_cog = self.bot.get_cog("AntiSpam")
        if not anti_spam_cog or not hasattr(anti_spam_cog, "manager"):
            embed = discord.Embed(
                title=tx("settings.settings_spam_protection"),
                description=tx("settings.not_loaded_spam_protection_module_is"),
                color=discord.Color.from_rgb(231, 76, 60),
            )
            return embed, None

        settings = anti_spam_cog.manager.get_settings(guild_id)
        enabled = settings.get("enabled", True)

        embed = discord.Embed(
            title=tx("settings.settings_spam_protection"),
            color=(
                discord.Color.from_rgb(46, 204, 113)
                if enabled
                else discord.Color.from_rgb(231, 76, 60)
            ),
            timestamp=datetime.now(TZ_OFFSET),
        )

        status_icon = (
            tx("settings.enabled") if enabled else tx("settings.disabled_891b9e")
        )
        embed.add_field(name=tx("blacklist.status"), value=status_icon, inline=True)
        embed.add_field(
            name=tx("settings.flood_detection"),
            value=tx(
                "settings.messages_seconds",
                v0=(settings.get("flood_messages", 10)),
                v1=(settings.get("flood_window", 10)),
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.moderation_action"),
            value=settings.get("flood_action", "mute"),
            inline=True,
        )

        embed.add_field(
            name=tx("settings.duplicate_detection"),
            value=(
                tx("settings.enabled")
                if settings.get("duplicate_enabled", True)
                else tx("settings.disabled_891b9e")
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.mention_detection"),
            value=(
                tx("settings.enabled")
                if settings.get("mention_enabled", True)
                else tx("settings.disabled_891b9e")
            ),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.link_detection"),
            value=(
                tx("settings.enabled")
                if settings.get("link_enabled", True)
                else tx("settings.disabled_891b9e")
            ),
            inline=True,
        )

        embed.add_field(
            name=tx("settings.automatic_escalation"),
            value=tx(
                "settings.escalates_after_violations",
                v0=(
                    tx("settings.enabled")
                    if settings.get("auto_escalate", True)
                    else tx("settings.disabled_891b9e")
                ),
                v1=(settings.get("escalate_strikes", 3)),
            ),
            inline=False,
        )

        white_roles = settings.get("whitelisted_roles", [])
        white_channels = settings.get("whitelisted_channels", [])
        embed.add_field(
            name=tx("settings.allowlist"),
            value=tx(
                "settings.roles_channels",
                v0=(len(white_roles)),
                v1=(len(white_channels)),
            ),
            inline=False,
        )

        embed.set_footer(text=tx("settings.use_anti_spam_to_change_detailed"))

        view = AntiSpamToggleView(guild_id, enabled, self)
        return embed, view

    def build_welcome_embed(self, guild_id: int) -> discord.Embed:
        """Build the welcome message settings panel."""
        management_cog = self.bot.get_cog("Management")
        if not management_cog:
            return discord.Embed(
                title=tx("settings.settings_welcome_messages"),
                description=tx("settings.not_loaded_management_module_is_unavailable"),
                color=discord.Color.from_rgb(231, 76, 60),
            )

        welcome = management_cog.service.get_welcome_config(str(guild_id))

        embed = discord.Embed(
            title=tx("settings.settings_welcome_messages"),
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now(TZ_OFFSET),
        )

        if not welcome:
            embed.description = tx(
                "settings.not_configured_welcome_messages_are_disabled"
            )
            embed.set_footer(text=tx("settings.use_welcome_set_to_configure_welcome"))
            return embed

        ch_id = welcome.get("channel_id")
        embed.add_field(
            name=tx("settings.delivery_channel"),
            value=f"<#{ch_id}>" if ch_id else tx("settings.not_configured"),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.dm_notification"),
            value=(
                tx("settings.enabled")
                if welcome.get("send_dm")
                else tx("settings.disabled_891b9e")
            ),
            inline=True,
        )

        msg = welcome.get("message", "")
        if msg:
            display_msg = msg[:200] + "..." if len(msg) > 200 else msg
            embed.add_field(
                name=tx("report.message_content"), value=display_msg, inline=False
            )

        auto_role = welcome.get("auto_role_id")
        if auto_role:
            embed.add_field(
                name=tx("settings.automatic_roles"),
                value=f"<@&{auto_role}>",
                inline=True,
            )

        embed.set_footer(text=tx("settings.use_welcome_to_change_detailed_settings"))
        return embed

    # ── Helpers ───────────────────────────────────────────────────────

    def _get_anti_spam_status(self, guild_id: int) -> str:
        """The anti-spam status as text."""
        anti_spam_cog = self.bot.get_cog("AntiSpam")
        if not anti_spam_cog or not hasattr(anti_spam_cog, "manager"):
            return tx("settings.not_loaded")
        settings = anti_spam_cog.manager.get_settings(guild_id)
        return (
            tx("settings.enabled")
            if settings.get("enabled", True)
            else tx("settings.disabled_891b9e")
        )

    def _get_welcome_status(self, guild_id: int) -> str:
        """The welcome message status as text."""
        management_cog = self.bot.get_cog("Management")
        if not management_cog:
            return tx("settings.not_loaded")
        welcome = management_cog.service.get_welcome_config(str(guild_id))
        if not welcome:
            return tx("settings.not_configured")
        return tx("settings.enabled")

    def _get_repo_count(self, guild_id: int) -> int:
        """How many repositories are tracked."""
        management_cog = self.bot.get_cog("Management")
        if not management_cog:
            return 0
        return len(management_cog.service.get_tracked_repos(str(guild_id)))

    def _get_age_guard_status(self, guild_id: int) -> str:
        """The age guard status as text."""
        from src.services.age_guard_service import AgeGuardService

        cfg = AgeGuardService().get_config(guild_id)
        if not cfg.get("enabled", False):
            return tx("settings.disabled_891b9e")
        has_adult = bool(cfg.get("adult_role_id"))
        has_punish = bool(cfg.get("punishment_role_id"))
        if has_adult and has_punish:
            return tx("settings.enabled")
        return tx("settings.enabled_incomplete_configuration")

    def build_age_guard_embed(self, guild_id: int) -> discord.Embed:
        """Build the age guard settings panel."""
        from src.services.age_guard_service import AgeGuardService

        cfg = AgeGuardService().get_config(guild_id)
        enabled = cfg.get("enabled", False)
        adult_role_id = cfg.get("adult_role_id")
        punishment_role_id = cfg.get("punishment_role_id")

        guild = self.bot.get_guild(guild_id)
        adult_role = guild.get_role(adult_role_id) if guild and adult_role_id else None
        punishment_role = (
            guild.get_role(punishment_role_id) if guild and punishment_role_id else None
        )

        embed = discord.Embed(
            title=tx("settings.settings_age_guard"),
            color=(
                discord.Color.from_rgb(46, 204, 113)
                if enabled
                else discord.Color.from_rgb(231, 76, 60)
            ),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("blacklist.status"),
            value=tx("settings.enabled") if enabled else tx("settings.disabled_891b9e"),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.adult_role"),
            value=adult_role.mention if adult_role else tx("settings.not_configured"),
            inline=True,
        )
        embed.add_field(
            name=tx("settings.penalty_role"),
            value=(
                punishment_role.mention
                if punishment_role
                else tx("settings.not_configured")
            ),
            inline=True,
        )
        embed.set_footer(text=tx("settings.use_age_guard_to_change_settings"))
        return embed
