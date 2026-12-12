"""/anti_spam commands for similar content, attachments, links and new accounts."""

import discord
from discord import app_commands

from src.cogs.features.anti_spam.group import anti_spam_group
from src.services.anti_spam import ACTION_BAN
from src.services.anti_spam import ACTION_KICK
from src.services.anti_spam import ACTION_MUTE
from src.services.anti_spam import action_name
from src.services.anti_spam import ACTION_WARN
from src.services.anti_spam import link_host
from src.services.anti_spam import VALID_ACTIONS
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class ContentCommands:
    """Similar content, attachments, links, domains and new accounts."""

    @anti_spam_group.command(
        name="similar",
        description="Set up detection of similar messages across channels and accounts",
    )
    @app_commands.describe(
        enabled="Whether it is on",
        channels="Channels one member posts alike messages in before it triggers",
        users="Accounts posting alike messages before it triggers",
        window="Time window in seconds",
        action="What to do",
    )
    @localized("interaction")
    async def similar_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        channels: int = 3,
        users: int = 4,
        window: int = 30,
        action: str = "mute",
    ) -> None:
        """Set up detection of similar content across channels and accounts."""
        if await self._outside_guild(interaction) or await self._bad_action(
            interaction, action, VALID_ACTIONS
        ):
            return
        await interaction.response.defer()
        channels, users, window = (
            max(2, channels),
            max(2, users),
            max(5, min(window, 600)),
        )
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "similar_enabled": enabled,
                "similar_channels": channels,
                "similar_users": users,
                "similar_window": window,
                "similar_action": action,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        await self._saved(
            interaction,
            tx("anti_spam.settings_similar_detection", v0=(status)),
            [
                (tx("anti_spam.channels_threshold"), str(channels)),
                (tx("anti_spam.accounts_threshold"), str(users)),
                (tx("anti_spam.time_window"), tx("audit_log.seconds", v0=(window))),
                (tx("anti_spam.action"), action_name(action, action)),
            ],
        )

    @anti_spam_group.command(
        name="attachment", description="Set up attachment and sticker spam detection"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        limit="Most attachments and stickers allowed in the time window",
        window="Time window in seconds",
        action="What to do",
    )
    @localized("interaction")
    async def attachment_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        limit: int = 8,
        window: int = 15,
        action: str = "delete",
    ) -> None:
        """Set up attachment and sticker spam detection."""
        if await self._outside_guild(interaction) or await self._bad_action(
            interaction, action, VALID_ACTIONS
        ):
            return
        await interaction.response.defer()
        limit, window = max(2, limit), max(5, min(window, 600))
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {
                "attachment_enabled": enabled,
                "attachment_limit": limit,
                "attachment_window": window,
                "attachment_action": action,
            },
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        await self._saved(
            interaction,
            tx("anti_spam.settings_attachment_detection", v0=(status)),
            [
                (tx("anti_spam.attachment_limit"), tx("anti_spam.items", v0=(limit))),
                (tx("anti_spam.time_window"), tx("audit_log.seconds", v0=(window))),
                (tx("anti_spam.action"), action_name(action, action)),
            ],
        )

    @anti_spam_group.command(
        name="phishing", description="Set up malicious link detection"
    )
    @app_commands.describe(
        enabled="Whether it is on",
        action="What to do besides deleting the message",
    )
    @localized("interaction")
    async def phishing_cmd(
        self,
        interaction: discord.Interaction,
        enabled: bool = True,
        action: str = "mute",
    ) -> None:
        """Set up malicious link detection."""
        if await self._outside_guild(interaction) or await self._bad_action(
            interaction, action, VALID_ACTIONS
        ):
            return
        await interaction.response.defer()
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {"phishing_enabled": enabled, "phishing_action": action},
        )
        status = tx("anti_spam.enable") if enabled else tx("anti_spam.disable")
        await self._saved(
            interaction,
            tx("anti_spam.settings_phishing_detection", v0=(status)),
            [(tx("anti_spam.action"), action_name(action, action))],
        )

    @anti_spam_group.command(
        name="domain", description="Trust or block a link domain for this server"
    )
    @app_commands.describe(
        kind="allow (never flagged) or block (always flagged)",
        action="add or remove",
        domain="The domain, like example.com",
    )
    @localized("interaction")
    async def domain_cmd(
        self,
        interaction: discord.Interaction,
        kind: str,
        action: str,
        domain: str,
    ) -> None:
        """Manage this server's domain allow and block lists."""
        if await self._outside_guild(interaction):
            return
        host = link_host(domain if "://" in domain else "https://" + domain.strip())
        if kind not in ("allow", "block") or action not in ("add", "remove"):
            await interaction.response.send_message(
                tx("anti_spam.failed_domain_usage"), ephemeral=True
            )
            return
        if "." not in host or len(host) > 253:
            await interaction.response.send_message(
                tx("anti_spam.failed_invalid_domain"), ephemeral=True
            )
            return
        await interaction.response.defer()
        key = "allowed_domains" if kind == "allow" else "blocked_domains"
        changed = await run_storage(
            self.manager.update_list, interaction.guild_id, key, action, host
        )
        if not changed:
            await interaction.followup.send(
                tx("anti_spam.info_no_changes"), ephemeral=True
            )
            return
        verb = tx("anti_spam.added") if action == "add" else tx("anti_spam.removed")
        listed = (
            tx("anti_spam.allowed_domains")
            if kind == "allow"
            else tx("anti_spam.blocked_domains")
        )
        await self._saved(
            interaction,
            tx("anti_spam.settings_domain_list_updated"),
            [(listed, f"{verb} `{host}`")],
        )

    @anti_spam_group.command(
        name="new_account",
        description="Set up what happens to very new accounts that join",
    )
    @app_commands.describe(
        hours="Accounts younger than this many hours are caught (0 = off)",
        action="What to do (kick recommended)",
    )
    @localized("interaction")
    async def new_account_cmd(
        self,
        interaction: discord.Interaction,
        hours: int = 0,
        action: str = "kick",
    ) -> None:
        """Set the new-account threshold."""
        allowed = [ACTION_WARN, ACTION_MUTE, ACTION_KICK, ACTION_BAN]
        if await self._outside_guild(interaction) or await self._bad_action(
            interaction, action, allowed
        ):
            return
        await interaction.response.defer()
        hours = max(0, min(hours, 24 * 90))
        await run_storage(
            self.manager.update_settings,
            interaction.guild_id,
            {"new_account_hours": hours, "new_account_action": action},
        )
        await self._saved(
            interaction,
            tx("anti_spam.settings_new_account_updated"),
            [
                (
                    tx("anti_spam.young_accounts"),
                    (
                        tx("anti_spam.younger_than_hours", v0=(hours))
                        if hours
                        else tx("anti_spam.off")
                    ),
                ),
                (tx("anti_spam.action"), action_name(action, action)),
            ],
        )
