"""Carrying out a decision: log it, act on the member, lock and unlock channels."""

import asyncio
from collections import defaultdict
from datetime import datetime
from datetime import timedelta
from typing import Iterable

import discord

from src.services.anti_spam import ACTION_BAN
from src.services.anti_spam import ACTION_DELETE
from src.services.anti_spam import ACTION_KICK
from src.services.anti_spam import ACTION_LOCKDOWN
from src.services.anti_spam import ACTION_MUTE
from src.services.anti_spam import ACTION_WARN
from src.services.anti_spam import detection_name
from src.services.anti_spam import TZ_OFFSET
from src.services.config_manager import get_guild_log_channel
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_storage


class Enforcement:
    """Acts on members and channels once a detection has decided what to do."""

    # ── Helpers ───────────────────────────────────────────────────────

    async def _send_log(self, guild_id: int, embed: discord.Embed) -> None:
        """Send a log to the configured channel."""
        log_channel_id = await run_storage(get_guild_log_channel, guild_id)
        if not log_channel_id:
            return
        try:
            ch = self.bot.get_channel(log_channel_id)
            if not ch:
                ch = await self.bot.fetch_channel(log_channel_id)
            if isinstance(ch, discord.abc.Messageable):
                await ch.send(embed=embed)
        except Exception:
            pass

    async def _execute_action(
        self,
        action: str,
        message: discord.Message,
        detail: str,
        detection_type: str,
    ) -> tuple[bool, str]:
        """Carry out a punishment. Returns (success, fail_reason)."""
        member = message.author
        guild = message.guild
        if (
            guild is None
            or not isinstance(member, discord.Member)
            or not isinstance(
                message.channel,
                (
                    discord.TextChannel,
                    discord.Thread,
                    discord.VoiceChannel,
                    discord.StageChannel,
                ),
            )
        ):
            return False, tx("anti_spam.unsupported_member_or_channel")
        s = self.manager.get_settings(guild.id)
        reason = tx(
            "anti_spam.spam_protection",
            v0=(detection_name(detection_type, detection_type)),
            v1=(detail),
        )

        try:
            if action == ACTION_WARN:
                try:
                    warn_embed = discord.Embed(
                        title=tx("anti_spam.warning_spam_protection"),
                        description=tx(
                            "anti_spam.this_activity_triggered_detection_further_violations",
                            v0=(detection_name(detection_type)),
                        ),
                        color=discord.Color.from_rgb(255, 200, 0),
                    )
                    await member.send(embed=warn_embed)
                except discord.Forbidden:
                    pass  # A blocked DM does not affect the main action

            elif action == ACTION_DELETE:
                try:
                    await message.channel.purge(
                        limit=15,
                        check=lambda m: m.author.id == member.id,
                    )
                except discord.HTTPException:
                    try:
                        await message.delete()
                    except discord.HTTPException:
                        pass

            elif action == ACTION_MUTE:
                duration = s.get("mute_duration", 3600)
                await member.timeout(timedelta(seconds=duration), reason=reason)
                try:
                    await message.channel.purge(
                        limit=10,
                        check=lambda m: m.author.id == member.id,
                    )
                except discord.HTTPException:
                    pass

            elif action == ACTION_KICK:
                try:
                    await message.channel.purge(
                        limit=15,
                        check=lambda m: m.author.id == member.id,
                    )
                except discord.HTTPException:
                    pass
                await guild.kick(member, reason=reason)

            elif action == ACTION_BAN:
                delete_days = s.get("ban_delete_days", 1)
                await guild.ban(
                    member,
                    reason=reason,
                    delete_message_days=delete_days,
                )

            elif action == ACTION_LOCKDOWN:
                await self._activate_lockdown(guild)

            return True, ""

        except discord.Forbidden:
            return False, tx("anti_spam.bot_lacks_permission")
        except Exception as exc:
            return False, str(exc)[:120]

    def _lockdown_lock(self, guild_id: int) -> asyncio.Lock:
        return self._lockdown_locks.setdefault(guild_id, asyncio.Lock())

    async def _activate_lockdown(self, guild: discord.Guild) -> None:
        """Start a lockdown: lock every text channel and store the original permissions.

        When raid_lift_minutes is above 0 the lockdown lifts itself after that long; being triggered again during a lockdown pushes it back.
        """
        async with self._lockdown_lock(guild.id):
            minutes = self.manager.get_settings(guild.id)["raid_lift_minutes"]
            until = (
                datetime.now(TZ_OFFSET).timestamp() + minutes * 60
                if minutes > 0
                else None
            )
            if self.manager.is_lockdown(guild.id) and guild.id not in self._unfinished:
                await run_storage(self.manager.save_lockdown_until, guild.id, until)
                return
            if until is None:
                self.manager.lockdown_until.pop(guild.id, None)
            else:
                self.manager.lockdown_until[guild.id] = until
            await self._lock_channels(guild)

    async def _lock_channels(self, guild: discord.Guild) -> None:
        if self.manager.is_lockdown(guild.id) and guild.id not in self._unfinished:
            return
        default_role = guild.default_role
        if guild.id in self._unfinished:
            # Finish a lockdown cut short: its snapshot still has the originals;
            # a channel made since gets its own before it is locked.
            channel_states = self._lockdown_states[guild.id]
            # Channels already on record keep their originals even if they refuse now.
            carried = set(channel_states)
            added = {
                channel.id: channel.overwrites_for(default_role).send_messages
                for channel in guild.text_channels
                if channel.id not in channel_states
            }
            if added:
                merged = {**channel_states, **added}
                await run_storage(self.manager.save_lockdown, guild.id, merged)
                channel_states = self._lockdown_states[guild.id] = merged  # saved
        else:
            carried = set()
            self.manager.set_lockdown(guild.id, True)
            # Store the original send_messages state before changing permissions: a restart midway can still restore it exactly
            channel_states = {
                channel.id: channel.overwrites_for(default_role).send_messages
                for channel in guild.text_channels
            }
            self._lockdown_states[guild.id] = channel_states
            try:
                await run_storage(self.manager.save_lockdown, guild.id, channel_states)
            except Exception:
                # Never lock what could not be unlocked after a restart; the next
                # raid tries again once storage works.
                self._lockdown_states.pop(guild.id, None)
                self.manager.set_lockdown(guild.id, False)
                raise
            self._unfinished.add(guild.id)
        untouched = []
        for channel in guild.text_channels:
            try:
                overwrite = channel.overwrites_for(default_role)
                overwrite.update(send_messages=False)
                await channel.set_permissions(
                    default_role,
                    overwrite=overwrite,
                    reason=tx("anti_spam.spam_protection_raid_lockdown_activated"),
                )
            except discord.Forbidden:
                # Never locked, so there is nothing to restore there later.
                untouched.append(channel.id)
        # A channel first seen now that refused the lock was never changed.
        channel_states = {
            cid: state
            for cid, state in channel_states.items()
            if cid in carried or cid not in untouched
        }
        self._lockdown_states[guild.id] = channel_states
        await run_storage(
            self.manager.save_lockdown, guild.id, channel_states, complete=True
        )
        self._unfinished.discard(guild.id)

    async def _deactivate_lockdown(
        self, guild: discord.Guild, only_if_due: bool = False
    ) -> list[int] | None:
        """Lift the lockdown and restore the permissions from before it.

        Returns the channels that are still locked (empty when all were restored),
        or None when only_if_due was asked and the lockdown is not due.
        """
        async with self._lockdown_lock(guild.id):
            if only_if_due and guild.id not in self.manager.due_lockdowns():
                return None  # a raid in the meantime put it off
            return await self._unlock_channels(guild)

    async def _unlock_channels(self, guild: discord.Guild) -> list[int]:
        channel_states = self._lockdown_states.get(guild.id, {})

        default_role = guild.default_role
        left: dict[int, bool | None] = {}
        # Only the channels this lockdown changed; any other keeps whatever it has.
        for channel in guild.text_channels:
            if channel.id not in channel_states:
                continue
            try:
                overwrite = channel.overwrites_for(default_role)
                # Restore the state from before the lockdown.
                overwrite.update(send_messages=channel_states[channel.id])
                await channel.set_permissions(
                    default_role,
                    overwrite=overwrite,
                    reason=tx("anti_spam.spam_protection_lockdown_lifted"),
                )
            except discord.NotFound:
                continue  # deleted meanwhile: nothing left to restore
            except discord.HTTPException:
                # Refused (permissions changed) or failed: keep what it is owed.
                left[channel.id] = channel_states[channel.id]
        if left:
            # Only these stay on record, still locked; the next lift starts from them.
            # The lockdown is now incomplete, like one cut short: a new raid
            # snapshots the reopened channels again and locks them all.
            await run_storage(
                self.manager.save_lockdown, guild.id, left, complete=False
            )
            self._lockdown_states[guild.id] = left
            self._unfinished.add(guild.id)
            return list(left)
        # Delete the record only after everything is restored; if it fails midway the original state is still there for the next lift
        try:
            await run_storage(self.manager.save_lockdown, guild.id, None)
        except Exception:
            # The channels are open again but the record stays: let the next raid
            # lock them anew from it, and lifting can still be retried.
            self._unfinished.add(guild.id)
            raise
        self._lockdown_states.pop(guild.id, None)
        self._unfinished.discard(guild.id)
        self.manager.set_lockdown(guild.id, False)
        self.manager.lockdown_until.pop(guild.id, None)
        self.manager.end_raid(guild.id)
        return []

    def _still_locked(self, channels: list[int]) -> discord.Embed:
        return discord.Embed(
            title=tx("anti_spam.lockdown_partly_lifted"),
            description=tx(
                "anti_spam.channels_still_locked",
                v0=" ".join(f"<#{channel}>" for channel in channels),
            ),
            color=discord.Color.from_rgb(241, 196, 15),
        )

    async def _punish_member(
        self, member: discord.Member, action: str, reason: str
    ) -> bool:
        """Act on members who were not caught through a message (joiners, accounts spamming together)."""
        guild = member.guild
        if (
            member.bot
            or member.id == guild.owner_id
            or member.guild_permissions.administrator
            or guild.me.top_role <= member.top_role
            or self.manager.is_whitelisted(guild.id, member, 0)
        ):
            return False
        s = self.manager.get_settings(guild.id)
        try:
            if action == ACTION_WARN:
                await member.send(
                    embed=discord.Embed(
                        title=tx("anti_spam.warning_spam_protection"),
                        description=reason,
                        color=discord.Color.from_rgb(255, 200, 0),
                    )
                )
            elif action == ACTION_MUTE:
                await member.timeout(
                    timedelta(seconds=s.get("mute_duration", 3600)), reason=reason
                )
            elif action == ACTION_KICK:
                await guild.kick(member, reason=reason)
            elif action == ACTION_BAN:
                await guild.ban(
                    member,
                    reason=reason,
                    delete_message_days=s.get("ban_delete_days", 1),
                )
            else:
                return False
            return True
        except discord.HTTPException:
            return False

    async def _delete_messages(
        self, guild: discord.Guild, messages: Iterable[tuple[int, int]]
    ) -> None:
        """Delete these messages in each channel (missing ones are skipped)."""
        by_channel: dict[int, list[int]] = defaultdict(list)
        for channel_id, message_id in messages:
            by_channel[channel_id].append(message_id)
        for channel_id, ids in by_channel.items():
            channel = guild.get_channel_or_thread(channel_id)
            if channel is None or not hasattr(channel, "delete_messages"):
                continue
            if len(ids) > 1:
                try:
                    for start in range(0, len(ids), 100):
                        await channel.delete_messages(
                            [discord.Object(i) for i in ids[start : start + 100]]
                        )
                    continue
                except discord.HTTPException:
                    pass  # some were gone already: one by one below
            for message_id in ids:
                try:
                    await channel.get_partial_message(message_id).delete()
                except discord.HTTPException:
                    continue
