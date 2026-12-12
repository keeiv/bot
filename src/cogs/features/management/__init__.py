"""Server management: the cog and what it does when a member joins."""

import asyncio

import discord
from discord.ext import commands

from src.cogs.features.management.auto_role_commands import AutoRoleCommands
from src.cogs.features.management.groups import auto_role
from src.cogs.features.management.groups import emoji
from src.cogs.features.management.groups import repo_track
from src.cogs.features.management.groups import role
from src.cogs.features.management.groups import welcome
from src.cogs.features.management.repo_commands import RepoCommands
from src.cogs.features.management.role_emoji_commands import RoleEmojiCommands
from src.cogs.features.management.welcome_commands import WelcomeCommands
from src.services.management_service import ManagementService
from src.services.management_service import MAX_WELCOME
from src.services.management_service import MAX_WELCOME_EMBED
from src.services.management_service import render_welcome
from src.utils.i18n import text as tx
from src.utils.lang_context import localized


class Management(
    RepoCommands,
    RoleEmojiCommands,
    WelcomeCommands,
    AutoRoleCommands,
    commands.Cog,
):
    """Server management commands: repository tracking, role assignment, emoji management and welcome messages."""

    # The parts add their commands to these groups.
    auto_role = auto_role
    emoji = emoji
    repo_track = repo_track
    role = role
    welcome = welcome

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.service = ManagementService()

        self._repo_poll_task.start()

    async def cog_unload(self) -> None:
        self._repo_poll_task.cancel()

    @commands.Cog.listener()
    @localized("member")
    async def on_member_join(self, member: discord.Member) -> None:
        guild_id = str(member.guild.id)

        # Handle welcome messages
        welcome_config = self.service.get_welcome_config(guild_id)
        if welcome_config:
            channel = member.guild.get_channel(welcome_config["channel_id"])

            if isinstance(
                channel,
                (
                    discord.TextChannel,
                    discord.Thread,
                    discord.VoiceChannel,
                    discord.StageChannel,
                ),
            ):
                message = render_welcome(
                    welcome_config["message"],
                    MAX_WELCOME_EMBED,
                    user=member.mention,
                    username=member.display_name,
                    server=member.guild.name,
                    count=member.guild.member_count,
                    created_at=member.guild.created_at.strftime("%Y/%m/%d"),
                )

                if "embed_title" in welcome_config or "embed_color" in welcome_config:
                    embed = discord.Embed(
                        title=welcome_config.get("embed_title"),
                        description=message,
                        color=welcome_config.get(
                            "embed_color", discord.Color.from_rgb(52, 152, 219)
                        ),
                    )
                    embed.set_thumbnail(
                        url=member.guild.icon.url if member.guild.icon else None
                    )
                    embed.set_footer(
                        text=tx(
                            "management.member_number", v0=(member.guild.member_count)
                        )
                    )
                    embed.set_author(
                        name=member.name, icon_url=member.display_avatar.url
                    )
                    await channel.send(embed=embed)
                else:
                    await channel.send(message[:MAX_WELCOME])

                # Send DM if enabled
                if welcome_config.get("send_dm", False):
                    try:
                        dm_message = render_welcome(
                            welcome_config["message"],
                            user=member.mention,
                            username=member.display_name,
                            server=member.guild.name,
                            count=member.guild.member_count,
                            created_at=member.guild.created_at.strftime("%Y/%m/%d"),
                        )
                        await member.send(dm_message)
                    except discord.Forbidden:
                        pass

                # Apply welcome auto-role if configured
                try:
                    auto_role_id = welcome_config.get("auto_role_id")
                    if auto_role_id:
                        role = member.guild.get_role(auto_role_id)
                        if role and not role.is_default() and not role.managed:
                            await member.add_roles(
                                role, reason=tx("management.automatic_welcome_role")
                            )
                except (discord.Forbidden, discord.HTTPException):
                    # Ignore permission and API errors so the welcome is not interrupted
                    pass

        await self._apply_auto_roles(member)

    @commands.Cog.listener()
    @localized("after")
    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ) -> None:
        """Apply the roles that need verification once a member passes Discord's membership screening."""
        if before.pending and not after.pending:
            await self._apply_auto_roles(after, verified_only=True)

    async def _apply_auto_roles(
        self, member: discord.Member, *, verified_only: bool = False
    ) -> None:
        guild_id = str(member.guild.id)
        auto_roles = self.service.get_auto_roles(guild_id)
        if auto_roles:
            for role_config in auto_roles:
                try:
                    requires_verification = role_config.get(
                        "require_verification", False
                    )
                    if verified_only and not requires_verification:
                        continue
                    # Check conditions
                    if role_config.get("min_members", 0) > member.guild.member_count:
                        continue

                    if requires_verification and member.pending:
                        continue

                    role = member.guild.get_role(role_config["role_id"])
                    if not role:
                        continue

                    # Apply delay if needed
                    if role_config.get("delay", 0) > 0:
                        await asyncio.sleep(role_config["delay"])

                    if requires_verification and member.pending:
                        continue
                    if role in member.roles:
                        continue

                    await member.add_roles(
                        role, reason=tx("management.automatic_role_assignment")
                    )

                except (discord.Forbidden, discord.HTTPException):
                    continue


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Management(bot))
