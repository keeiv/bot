"""/repo_track and the poll that reports new commits and pull requests."""

import discord
from discord import app_commands
from discord.ext import tasks

from src.cogs.features.management.groups import repo_track
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage


class RepoCommands:
    """Repository tracking."""

    @repo_track.command(name="add", description="Follow keeiv/bot")
    @app_commands.describe(channel="The channel for notifications")
    @localized("interaction")
    async def repo_track_add(
        self, interaction: discord.Interaction, channel: discord.TextChannel
    ) -> None:
        await interaction.response.defer(thinking=True, ephemeral=False)
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.followup.send(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.followup.send(
                tx("management.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        guild_id = str(interaction.guild.id)
        repo_key = "keeiv/bot"
        owner = "keeiv"
        repo = "bot"

        await run_storage(
            self.service.add_tracked_repo, guild_id, owner, repo, channel.id
        )
        await interaction.followup.send(
            tx(
                "management.success_tracking_updates_for_in",
                v0=(channel.mention),
                v1=(repo_key),
            )
        )

    @repo_track.command(name="remove", description="Stop following keeiv/bot")
    @localized("interaction")
    async def repo_track_remove(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(thinking=True, ephemeral=False)
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.followup.send(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.followup.send(
                tx("management.failed_the_manage_channels_permission_is"),
                ephemeral=True,
            )
            return

        guild_id = str(interaction.guild.id)
        repo_key = "keeiv/bot"

        if await run_storage(self.service.remove_tracked_repo, guild_id, repo_key):
            await interaction.followup.send(
                tx("management.success_stopped_tracking", v0=(repo_key))
            )
        else:
            await interaction.followup.send(
                tx("management.info_is_not_being_tracked", v0=(repo_key)),
                ephemeral=True,
            )

    @repo_track.command(name="status", description="Show what is being followed")
    @localized("interaction")
    async def repo_track_status(self, interaction: discord.Interaction) -> None:
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        guild_id = str(interaction.guild.id)

        repos = self.service.get_tracked_repos(guild_id)
        if not repos:
            await interaction.response.send_message(
                tx("management.info_no_repositories_are_being_tracked"), ephemeral=True
            )
            return

        embed = discord.Embed(
            title=tx("management.keeiv_bot_tracking_status"),
            color=discord.Color.from_rgb(52, 152, 219),
        )

        repo_key = "keeiv/bot"
        if repo_key in repos:
            data = repos[repo_key]
            channel = self.bot.get_channel(data["channel_id"])
            channel_name = (
                channel.mention
                if channel
                else tx("management.unknown_channel", v0=(data["channel_id"]))
            )

            embed.add_field(
                name=repo_key,
                value=tx(
                    "management.channel_last_commit_last_pr",
                    v0=(channel_name),
                    v1=(data.get("last_commit", tx("management.none_yet"))),
                    v2=(data.get("last_pr", tx("management.none_yet"))),
                ),
                inline=False,
            )
        else:
            embed.description = tx("management.the_keeiv_bot_repository_is_not")

        await interaction.response.send_message(embed=embed)

    @tasks.loop(minutes=5)
    async def _repo_poll_task(self) -> None:
        """Check the repositories for updates every 5 minutes."""
        configs = self.service.get_all_configs()
        for guild_id, guild_config in configs.items():
            if "tracked_repos" not in guild_config or not guild_config["tracked_repos"]:
                continue

            for repo_key, repo_data in list(guild_config["tracked_repos"].items()):
                await self._poll_repository(guild_id, repo_key, repo_data)

    @localized("guild_id")
    async def _poll_repository(self, guild_id, repo_key, repo_data) -> None:
        try:
            events = await self.service.check_repo_updates(
                guild_id, repo_key, repo_data
            )
            for event in events:
                channel = self.bot.get_channel(event["channel_id"])
                if not isinstance(
                    channel,
                    (
                        discord.TextChannel,
                        discord.Thread,
                        discord.VoiceChannel,
                        discord.StageChannel,
                    ),
                ):
                    continue
                if event["type"] == "commit":
                    embed = discord.Embed(
                        title=event["title"],
                        description=event["description"],
                        url=event["url"],
                        color=discord.Color.from_rgb(46, 204, 113),
                    )
                    embed.set_author(
                        name=event["author_name"],
                        url=event["author_url"],
                        icon_url=event["author_avatar"],
                    )
                    embed.add_field(name="[SHA]", value=event["sha"], inline=True)
                    embed.add_field(
                        name=tx("management.date"), value=event["date"], inline=True
                    )
                    await channel.send(embed=embed)
                elif event["type"] == "pr":
                    embed = discord.Embed(
                        title=event["title"],
                        description=event["description"],
                        url=event["url"],
                        color=discord.Color.from_rgb(230, 126, 34),
                    )
                    embed.set_author(
                        name=event["author_name"],
                        url=event["author_url"],
                        icon_url=event["author_avatar"],
                    )
                    embed.add_field(
                        name=tx("management.pr_number"),
                        value=event["pr_number"],
                        inline=True,
                    )
                    embed.add_field(
                        name=tx("management.status"), value=event["state"], inline=True
                    )
                    await channel.send(embed=embed)
        except Exception as e:
            print(f"Error checking {repo_key}: {e}")
            return
