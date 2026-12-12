"""Anti-nuke: counting destructive moderator actions and stopping whoever does them."""

import logging

import discord
from discord.ext import commands

from src.cogs.features.anti_spam.constants import AUDIT_KINDS
from src.cogs.features.anti_spam.constants import DANGEROUS_PERMISSIONS
from src.services.anti_spam import ACTION_BAN
from src.services.anti_spam import ACTION_KICK
from src.services.anti_spam import action_name
from src.services.anti_spam import create_nuke_alert_embed
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

log = logging.getLogger(__name__)


class NukeGuard:
    """Watches the audit log for mass deletions, bans and kicks."""

    async def _disarm(
        self, guild: discord.Guild, member: discord.Member | None, action: str
    ) -> str:
        """Act on someone doing mass damage; return what was done."""
        if member is None:
            return tx("anti_spam.nuke_member_gone")
        me = guild.me
        if member.top_role >= me.top_role:
            return tx("anti_spam.nuke_role_too_high")
        reason = tx("anti_spam.nuke_reason")
        try:
            if action == ACTION_BAN:
                await guild.ban(member, reason=reason, delete_message_days=0)
                return action_name(ACTION_BAN)
            if action == ACTION_KICK:
                await guild.kick(member, reason=reason)
                return action_name(ACTION_KICK)
            removable = [
                r
                for r in member.roles
                if not r.is_default() and not r.managed and r < me.top_role
            ]
            if removable:
                # saved before removing, so nuke_restore can always give them back
                await run_storage(
                    self.manager.save_strip,
                    guild.id,
                    member.id,
                    [r.id for r in removable],
                )
                await member.remove_roles(*removable, reason=reason)
            value = 0
            for role in member.roles:
                if role not in removable:
                    value |= role.permissions.value
            kept = discord.Permissions(value)
            if any(getattr(kept, name) for name in DANGEROUS_PERMISSIONS):
                await guild.kick(member, reason=reason)
                return tx("anti_spam.nuke_stripped_and_kicked", v0=(len(removable)))
            return tx("anti_spam.nuke_stripped", v0=(len(removable)))
        except discord.Forbidden:
            return tx("anti_spam.bot_lacks_permission")
        except discord.HTTPException as exc:
            return str(exc)[:120]

    @localized("guild")
    async def _stop_nuker(
        self, guild: discord.Guild, actor_id: int, result: tuple[str, str, str]
    ) -> None:
        _, action, detail = result
        member = guild.get_member(actor_id)
        if member is None:
            try:
                member = await guild.fetch_member(actor_id)
            except discord.HTTPException:
                member = None
        outcome = await self._disarm(guild, member, action)
        embed = create_nuke_alert_embed(guild.name, guild.id, actor_id, detail, outcome)
        await self._send_log(guild.id, embed)
        try:
            owner = guild.owner or await self.bot.fetch_user(guild.owner_id)
            await owner.send(embed=embed)
        except discord.HTTPException:
            pass  # DMs closed: the log channel has it

    async def count_moderation(
        self, guild: discord.Guild, actor_id: int, kind: str, target_id: int
    ) -> None:
        """Count a kick or ban a moderator made through BOT.

        The audit log names BOT., so it is counted here for the person who asked.
        """
        if actor_id == guild.owner_id:
            return
        try:
            result = self.manager.check_nuke(guild.id, actor_id, kind, target_id)
            if result:
                await self._stop_nuker(guild, actor_id, result)
        except Exception:
            log.exception("Could not count a moderation action in %s", guild.id)

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry) -> None:
        """Anti-nuke: one member deleting channels or roles, banning, kicking or creating webhooks in bulk within a short time."""
        kind = AUDIT_KINDS.get(entry.action)
        guild = entry.guild
        actor_id = entry.user_id
        if kind is None or actor_id is None or actor_id == guild.owner_id:
            return
        if self.bot.user is not None and actor_id == self.bot.user.id:
            return  # BOT.'s own; moderators' commands arrive through count_moderation
        target = getattr(entry, "target", None)
        result = self.manager.check_nuke(
            guild.id, actor_id, kind, getattr(target, "id", None)
        )
        if result:
            await self._stop_nuker(guild, actor_id, result)
