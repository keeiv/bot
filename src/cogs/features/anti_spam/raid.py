"""Members joining: raid handling, new accounts and the joined-together report."""

import asyncio
from datetime import datetime
from typing import Any

import discord
from discord.ext import commands

from src.cogs.features.anti_spam.constants import JOIN_REPORT_DELAY
from src.cogs.features.anti_spam.constants import JOIN_REPORT_LINES
from src.services.anti_spam import ACTION_BAN
from src.services.anti_spam import ACTION_KICK
from src.services.anti_spam import ACTION_LOCKDOWN
from src.services.anti_spam import action_name
from src.services.anti_spam import create_raid_alert_embed
from src.services.anti_spam import detection_name
from src.services.anti_spam import Evidence
from src.services.anti_spam import raid_member_action
from src.services.anti_spam import TZ_OFFSET
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class RaidGuard:
    """Handles joins: raids, accounts that are too new, and one report for a wave."""

    def _report_join(
        self,
        guild: discord.Guild,
        member: discord.Member,
        detection: str,
        action: str,
        ok: bool,
    ) -> None:
        """Note one join action; a few seconds later it goes to the log with the others from the same moment."""
        pending = self._join_reports.setdefault(guild.id, [])
        pending.append(
            tx(
                "anti_spam.join_report_line",
                v0=(member.mention),
                v1=(member.id),
                v2=(detection_name(detection, detection)),
                v3=(action_name(action, action)),
                v4=(tx("anti_spam.done") if ok else tx("anti_spam.not_done")),
            )
        )
        if len(pending) == 1:
            task = asyncio.get_running_loop().create_task(
                self._flush_join_reports(guild)
            )
            self._report_tasks.add(task)
            task.add_done_callback(self._report_tasks.discard)

    async def _flush_join_reports(self, guild: discord.Guild) -> None:
        await asyncio.sleep(JOIN_REPORT_DELAY)
        lines = self._join_reports.pop(guild.id, [])
        if not lines:
            return
        shown = lines[:JOIN_REPORT_LINES]
        if len(lines) > len(shown):
            shown.append(tx("anti_spam.and_more", v0=(len(lines) - len(shown))))
        await self._send_log(
            guild.id,
            discord.Embed(
                title=tx("anti_spam.join_report_title", v0=(len(lines))),
                description="\n".join(shown),
                color=discord.Color.from_rgb(255, 120, 0),
                timestamp=datetime.now(TZ_OFFSET),
            ),
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        """Watch members joining: the new-account threshold and raid detection."""
        if member.bot:
            return
        # Both checks before anything that waits, the language lookup included: a
        # moderator banning this account meanwhile must already find it among the raid's.
        gate = self.manager.check_new_account(member.guild.id, member.created_at)
        evidence = Evidence()
        result = self.manager.check_member_join(
            member.guild.id, member.id, member.created_at, evidence
        )
        if gate or result:
            await self._handle_join(member, gate, result, evidence)

    @localized("member")
    async def _handle_join(
        self,
        member: discord.Member,
        gate: Any,
        result: Any,
        evidence: Evidence,
    ) -> None:
        guild = member.guild
        s = self.manager.get_settings(guild.id)

        removed = False
        if gate:
            det, action, detail = gate
            if action in (ACTION_KICK, ACTION_BAN):
                try:
                    await member.send(
                        tx(
                            "anti_spam.new_account_dm",
                            v0=(guild.name),
                            v1=(s["new_account_hours"]),
                        )
                    )
                except discord.HTTPException:
                    pass  # DMs closed
            ok = await self._punish_member(
                member,
                action,
                tx(
                    "anti_spam.spam_protection",
                    v0=(detection_name(det)),
                    v1=(detail()),
                ),
            )
            removed = ok and action in (ACTION_KICK, ACTION_BAN)
            self._report_join(guild, member, det, action, ok)

        if not result:
            return
        det, action, detail = result
        reason = tx(
            "anti_spam.spam_protection", v0=(detection_name(det)), v1=(detail())
        )

        if not evidence.wave:
            # A new account that joined during a raid
            if not removed:
                ok = await self._punish_member(member, action, reason)
                self._report_join(guild, member, det, action, ok)
            return

        embed = create_raid_alert_embed(
            guild_name=guild.name,
            guild_id=guild.id,
            join_count=s["raid_joins"],
            window=s["raid_window"],
            action=action,
        )
        member_action = raid_member_action(s)
        handled = 0
        for user_id in evidence.users if member_action else ():
            raider = guild.get_member(user_id)
            if raider is not None and await self._punish_member(
                raider, member_action, reason
            ):
                handled += 1
        if evidence.users and member_action:
            embed.add_field(
                name=tx("anti_spam.raid_handled"),
                value=tx(
                    "anti_spam.raid_handled_value",
                    v0=(handled),
                    v1=(len(evidence.users)),
                    v2=(action_name(member_action)),
                ),
                inline=False,
            )
        if s["raid_lift_minutes"] > 0 and action == ACTION_LOCKDOWN:
            embed.add_field(
                name=tx("anti_spam.auto_lift"),
                value=tx("anti_spam.after_minutes", v0=(s["raid_lift_minutes"])),
                inline=True,
            )

        await self._send_log(guild.id, embed)

        if action == ACTION_LOCKDOWN:
            await self._activate_lockdown(guild)
