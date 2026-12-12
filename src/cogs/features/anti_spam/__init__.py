"""Spam and raid protection: the cog, its message listener and the lockdown timer."""

import asyncio
import logging

import discord
from discord.ext import commands
from discord.ext import tasks

from src.cogs.features.anti_spam.constants import GREEN
from src.cogs.features.anti_spam.content_commands import ContentCommands
from src.cogs.features.anti_spam.enforcement import Enforcement
from src.cogs.features.anti_spam.group import anti_spam_group
from src.cogs.features.anti_spam.guard_commands import GuardCommands
from src.cogs.features.anti_spam.nuke import NukeGuard
from src.cogs.features.anti_spam.raid import RaidGuard
from src.cogs.features.anti_spam.status_commands import StatusCommands
from src.cogs.features.anti_spam.threshold_commands import ThresholdCommands
from src.services.anti_spam import ACTION_BAN
from src.services.anti_spam import ACTION_DELETE
from src.services.anti_spam import ACTION_MUTE
from src.services.anti_spam import ACTION_SEVERITY
from src.services.anti_spam import ACTION_WARN
from src.services.anti_spam import AntiSpamManager
from src.services.anti_spam import create_anti_spam_log_embed
from src.services.anti_spam import DETECT_COORDINATED
from src.services.anti_spam import DETECT_PHISHING
from src.services.anti_spam import detection_name
from src.services.anti_spam import Evidence
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

log = logging.getLogger(__name__)


class AntiSpam(
    Enforcement,
    RaidGuard,
    NukeGuard,
    ThresholdCommands,
    ContentCommands,
    GuardCommands,
    StatusCommands,
    commands.Cog,
):
    """Anti-raid system: layered detection, automatic escalation, raid protection.

    The cog is assembled from parts that each hold one responsibility; they
    share this class's state and reach each other through ``self``.
    """

    # The parts add their commands to this one group.
    anti_spam_group = anti_spam_group

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.manager = AntiSpamManager()
        # guild_id -> {channel_id -> original send_messages (True/False/None)};
        # kept in storage too, so a lockdown can still be lifted after a restart
        self._lockdown_states: dict[int, dict[int, bool | None]]
        # lockdowns cut short (a restart or an error mid-way), finished on the next raid
        self._unfinished: set[int]
        self._lockdown_states, self._unfinished = self.manager.load_lockdowns()
        # one lockdown change at a time per server (a raid keeps triggering it)
        self._lockdown_locks: dict[int, asyncio.Lock] = {}
        # guild_id -> lines waiting to be reported together
        self._join_reports: dict[int, list[str]] = {}
        self._report_tasks: set[asyncio.Task[None]] = set()

    async def cog_load(self) -> None:
        self._lift_loop.start()

    async def cog_unload(self) -> None:
        self._lift_loop.cancel()

    @tasks.loop(seconds=60)
    async def _lift_loop(self) -> None:
        """Lift lockdowns whose time is up, and drop detection records that expired."""
        self.manager.prune()
        for guild_id in self.manager.due_lockdowns():
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                continue
            try:
                await self._auto_lift(guild)
            except Exception:
                log.exception("Could not lift the lockdown of guild %s", guild_id)

    @_lift_loop.before_loop
    async def _before_lift_loop(self) -> None:
        await self.bot.wait_until_ready()

    @localized("guild")
    async def _auto_lift(self, guild: discord.Guild) -> None:
        left = await self._deactivate_lockdown(guild, only_if_due=True)
        if left is None:
            return
        if left:
            # Retrying every minute would not fix permissions; wait for an admin.
            await run_storage(self.manager.save_lockdown_until, guild.id, None)
            await self._send_log(guild.id, self._still_locked(left))
            return
        await self._send_log(
            guild.id,
            discord.Embed(
                title=tx("anti_spam.lockdown_auto_lifted"),
                description=tx(
                    "anti_spam.channel_sending_permissions_have_been_restored"
                ),
                color=GREEN,
            ),
        )

    # ── Listeners ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    @localized("message")
    async def on_message(self, message: discord.Message) -> None:
        """Watch messages: layered detection."""
        if message.author.bot or message.guild is None:
            return

        # Skipped by permission: administrators, and members the bot cannot punish
        member = message.author
        if isinstance(member, discord.Member):
            if member.guild_permissions.administrator:
                return
            if message.guild.me.top_role <= member.top_role:
                return

        # Catch invite links early
        if self.manager.is_invite_link(message.content or "", message.guild.id):
            try:
                await message.delete()
            except discord.HTTPException:
                pass

        evidence = Evidence()
        triggers = self.manager.check_message(
            guild_id=message.guild.id,
            user_id=message.author.id,
            content=message.content or "",
            channel_id=message.channel.id,
            member=message.author,
            message_id=message.id,
            attachments=[f"{a.filename}:{a.size}" for a in message.attachments],
            stickers=[str(sticker.id) for sticker in message.stickers],
            evidence=evidence,
        )

        if not triggers:
            return

        # Carry out the most severe action
        triggers.sort(key=lambda t: ACTION_SEVERITY.get(t[1], 0), reverse=True)
        worst_det, worst_action, worst_detail = triggers[0]
        strike_count = self.manager.get_user_strikes(
            message.guild.id, message.author.id
        )

        # Malicious links are deleted first whatever the action, so nobody else can click them
        if any(det == DETECT_PHISHING for det, _, _ in triggers):
            try:
                await message.delete()
            except discord.HTTPException:
                pass

        # Carry out the action
        action_ok, fail_reason = await self._execute_action(
            worst_action, message, worst_detail, worst_det
        )

        # For delete and above: also clear this member's recent messages in every channel (every member's, for multi-account spam)
        severities = [ACTION_SEVERITY.get(action, 0) for _, action, _ in triggers]
        if any(
            ACTION_SEVERITY[ACTION_DELETE] <= severity <= ACTION_SEVERITY[ACTION_BAN]
            for severity in severities
        ):
            await self._delete_messages(message.guild, evidence.messages)

        # Multi-account spam: the other accounts are handled by this rule, even if this member also triggered a heavier one
        others = 0
        wave = next((t for t in triggers if t[0] == DETECT_COORDINATED), None)
        if wave and evidence.users:
            reason = tx(
                "anti_spam.spam_protection",
                v0=(detection_name(wave[0], wave[0])),
                v1=(wave[2]),
            )
            # At most a timeout for those not caught in the act: it undoes itself
            # if someone did set them up.
            action = wave[1] if wave[1] in (ACTION_WARN, ACTION_MUTE) else ACTION_MUTE
            for user_id in evidence.users:
                other = message.guild.get_member(user_id)
                if other is not None and await self._punish_member(
                    other, action, reason
                ):
                    others += 1
                    self.manager.reset_user(message.guild.id, user_id)

        # Send the log
        embed = create_anti_spam_log_embed(
            user_id=message.author.id,
            user_name=str(message.author),
            guild_id=message.guild.id,
            guild_name=message.guild.name,
            channel_id=message.channel.id,
            detection_type=worst_det,
            action=worst_action,
            detail=worst_detail,
            strike_count=strike_count,
        )

        if others:
            embed.add_field(
                name=tx("anti_spam.also_handled"),
                value=tx("anti_spam.accounts", v0=(others)),
                inline=True,
            )

        # List every trigger when there are several
        if len(triggers) > 1:
            others = "\n".join(
                f"- {detection_name(d, d)}: {det}" for d, _, det in triggers[1:]
            )
            embed.add_field(
                name=tx("anti_spam.other_trigger"), value=others, inline=False
            )

        # If the action failed, say why in the log
        if not action_ok:
            embed.add_field(
                name=tx("anti_spam.warning_action_failed"),
                value=fail_reason or tx("anti_spam.unknown_reason"),
                inline=False,
            )

        await self._send_log(message.guild.id, embed)

        # Reset the record only for actions that succeeded, so a failure does not lose violations not yet handled
        if action_ok:
            self.manager.reset_user(message.guild.id, message.author.id)


async def setup(bot: commands.Bot) -> None:
    """Load the cog."""
    await bot.add_cog(AntiSpam(bot))
