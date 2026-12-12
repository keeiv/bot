"""Reviewing an appearance change: by AI first, by a developer when AI cannot decide."""

import base64
from datetime import datetime
import uuid

import discord

from src.cogs.core.bot_appearance.views import AppearanceApprovalView
from src.config.constants import DEVELOPER_IDS
from src.services import moderation_protocol as review_protocol
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.time_utils import TZ_OFFSET


class Review:
    """Sends a change for review, applies it, and tells the developers."""

    @localized("interaction")
    async def send_approval_request(
        self,
        interaction: discord.Interaction,
        change_type: str,
        image_bytes: bytes,
        content_type: str,
        image_url: str,
    ) -> None:
        """Send the review request to the developers."""
        if (
            interaction.guild is None
            or interaction.guild_id is None
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                tx("bot_appearance.this_feature_is_only_available_in"), ephemeral=True
            )
            return
        request_id = str(uuid.uuid4())[:8]

        self.service.add_request(
            request_id,
            {
                "guild_id": interaction.guild_id,
                "guild_name": interaction.guild.name,
                "type": change_type,
                "image_bytes": image_bytes,
                "content_type": content_type,
                "requester_id": interaction.user.id,
                "channel_id": interaction.channel_id,
                "created_at": datetime.now(TZ_OFFSET).isoformat(),
            },
        )

        type_name = (
            tx("bot_appearance.avatar")
            if change_type == "avatar"
            else tx("bot_appearance.banner")
        )
        embed = discord.Embed(
            title=tx("bot_appearance.review_bot_change_request", v0=(type_name)),
            color=discord.Color.from_rgb(241, 196, 15),
            timestamp=datetime.now(TZ_OFFSET),
        )
        embed.add_field(
            name=tx("bot_appearance.server"),
            value=f"{interaction.guild.name} ({interaction.guild_id})",
            inline=False,
        )
        embed.add_field(
            name=tx("bot_appearance.requester"),
            value=f"<@{interaction.user.id}> ({interaction.user.id})",
            inline=False,
        )
        embed.add_field(
            name=tx("bot_appearance.change_type"), value=type_name, inline=True
        )
        embed.add_field(
            name=tx("bot_appearance.request_id"), value=request_id, inline=True
        )
        embed.set_image(url=image_url)
        embed.set_footer(
            text=tx("bot_appearance.this_change_request_is_awaiting_review")
        )

        try:
            for dev_id in DEVELOPER_IDS:
                developer = await self.bot.fetch_user(dev_id)
                view = AppearanceApprovalView(request_id, self)
                await developer.send(embed=embed, view=view)
        except Exception as e:
            self.service.remove_request(request_id)
            raise RuntimeError(tx("bot_appearance.could_not_notify_developers", v0=(e)))

    async def apply_change(
        self, guild_id: int, change_type: str, image_bytes: bytes, content_type: str
    ) -> None:
        """Set the bot's avatar or banner in one server."""
        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{content_type};base64,{b64}"
        route = discord.http.Route(
            "PATCH", "/guilds/{guild_id}/members/@me", guild_id=guild_id
        )
        payload_key = "avatar" if change_type == "avatar" else "banner"
        await self.bot.http.request(route, json={payload_key: data_uri})

    @localized("interaction")
    async def review_with_ai(
        self,
        interaction: discord.Interaction,
        change_type: str,
        image: discord.Attachment,
        image_bytes: bytes,
    ) -> bool:
        """Let the AI models decide. True means the request is settled.

        False means the AI could not give an answer (no backend, it is off, a
        model failed or ran out of quota), and the caller goes on with the
        human review as before.
        """
        if interaction.guild is None or not await self.review.available():
            return False
        type_name = (
            tx("bot_appearance.avatar")
            if change_type == "avatar"
            else tx("bot_appearance.banner")
        )
        await interaction.edit_original_response(
            embed=discord.Embed(
                title=tx("bot_appearance.ai_reviewing_title", v0=(type_name)),
                description=tx("bot_appearance.ai_reviewing_description"),
                color=discord.Color.from_rgb(241, 196, 15),
            )
        )
        outcome = await self.review.review(image.filename or "image", image_bytes)
        if outcome.verdict == review_protocol.UNAVAILABLE:
            return False
        if outcome.verdict == review_protocol.REJECTED:
            names = ", ".join(
                tx(f"bot_appearance.ai_category_{c}") for c in outcome.categories
            )
            await interaction.edit_original_response(
                embed=discord.Embed(
                    title=tx("bot_appearance.ai_rejected_title", v0=(type_name)),
                    description=tx(
                        "bot_appearance.ai_rejected_description",
                        v0=(names or tx("bot_appearance.ai_category_tos")),
                    ),
                    color=discord.Color.from_rgb(231, 76, 60),
                )
            )
            await self.tell_developers(
                interaction,
                tx(
                    "bot_appearance.ai_dev_rejected",
                    v0=(type_name),
                    v1=(
                        outcome.reviewer
                        or tx("bot_appearance.ai_stage", v0=(outcome.stage))
                    ),
                ),
                names,
                discord.Color.from_rgb(231, 76, 60),
            )
            return True
        try:
            await self.apply_change(
                interaction.guild.id, change_type, image_bytes, image.content_type or ""
            )
        except Exception as e:
            await interaction.edit_original_response(
                embed=discord.Embed(
                    description=tx(
                        "bot_appearance.failed_could_not_apply_change", v0=(e)
                    ),
                    color=discord.Color.from_rgb(231, 76, 60),
                )
            )
            return True
        embed = discord.Embed(
            title=tx("bot_appearance.success_updated", v0=(type_name)),
            description=tx("bot_appearance.applied_to", v0=(interaction.guild.name)),
            color=discord.Color.from_rgb(46, 204, 113),
        )
        embed.set_footer(text=tx("bot_appearance.ai_approved_footer"))
        await interaction.edit_original_response(embed=embed)
        await self.tell_developers(
            interaction,
            tx("bot_appearance.ai_dev_approved", v0=(type_name)),
            "",
            discord.Color.from_rgb(46, 204, 113),
            image_url=image.url,
        )
        return True

    async def tell_developers(
        self,
        interaction: discord.Interaction,
        title: str,
        detail: str,
        color: discord.Color,
        image_url: str | None = None,
    ) -> None:
        """A short note for the developers about what the AI decided."""
        guild = interaction.guild
        embed = discord.Embed(title=title, description=detail or None, color=color)
        embed.add_field(
            name=tx("bot_appearance.server"),
            value=f"{guild.name} ({guild.id})" if guild else "-",
            inline=False,
        )
        embed.add_field(
            name=tx("bot_appearance.requester"),
            value=f"<@{interaction.user.id}> ({interaction.user.id})",
            inline=False,
        )
        if image_url:  # only an approved (safe) image is shown again
            embed.set_image(url=image_url)
        for dev_id in DEVELOPER_IDS:
            try:
                developer = await self.bot.fetch_user(dev_id)
                await developer.send(embed=embed)
            except Exception:
                continue  # a note must never undo the decision

    @localized("interaction")
    async def handle_approval(
        self,
        interaction: discord.Interaction,
        request_id: str,
        approved: bool,
    ) -> None:
        """Handle the outcome of a review."""
        request = self.service.remove_request(request_id)
        if not request:
            await interaction.response.send_message(
                tx("bot_appearance.failed_this_request_has_expired_or"), ephemeral=True
            )
            return

        change_type = request["type"]
        type_name = (
            tx("bot_appearance.avatar")
            if change_type == "avatar"
            else tx("bot_appearance.banner")
        )

        if approved:
            guild = self.bot.get_guild(request["guild_id"])
            if not guild:
                await interaction.response.send_message(
                    tx("bot_appearance.failed_server_not_found"), ephemeral=True
                )
                return

            await interaction.response.defer()
            try:
                await self.apply_change(
                    guild.id,
                    change_type,
                    request["image_bytes"],
                    request["content_type"],
                )

                # Update the review message
                embed = discord.Embed(
                    title=tx("bot_appearance.approved_change", v0=(type_name)),
                    description=tx(
                        "bot_appearance.applied_to", v0=(request["guild_name"])
                    ),
                    color=discord.Color.from_rgb(46, 204, 113),
                )
                await interaction.edit_original_response(embed=embed, view=None)

                # Tell the applicant
                try:
                    channel = self.bot.get_channel(request["channel_id"])
                    if isinstance(
                        channel,
                        (
                            discord.TextChannel,
                            discord.Thread,
                            discord.VoiceChannel,
                            discord.StageChannel,
                        ),
                    ):
                        notify_embed = discord.Embed(
                            title=tx("bot_appearance.success_updated", v0=(type_name)),
                            description=(
                                tx(
                                    "bot_appearance.the_change_requested_by_was_approved",
                                    v0=(request["requester_id"]),
                                    v1=(type_name),
                                )
                            ),
                            color=discord.Color.from_rgb(46, 204, 113),
                        )
                        await channel.send(embed=notify_embed)
                except Exception:
                    pass

            except Exception as e:
                await interaction.followup.send(
                    tx("bot_appearance.failed_could_not_apply_change", v0=(e)),
                    ephemeral=True,
                )
        else:
            # Rejected
            embed = discord.Embed(
                title=tx("bot_appearance.rejected_change", v0=(type_name)),
                description=tx(
                    "bot_appearance.the_request_from_was_rejected",
                    v0=(request["guild_name"]),
                ),
                color=discord.Color.from_rgb(231, 76, 60),
            )
            await interaction.response.edit_message(embed=embed, view=None)

            # Tell the applicant
            try:
                channel = self.bot.get_channel(request["channel_id"])
                if isinstance(
                    channel,
                    (
                        discord.TextChannel,
                        discord.Thread,
                        discord.VoiceChannel,
                        discord.StageChannel,
                    ),
                ):
                    notify_embed = discord.Embed(
                        title=tx(
                            "bot_appearance.rejected_change_not_approved",
                            v0=(type_name),
                        ),
                        description=(
                            tx(
                                "bot_appearance.the_change_requested_by_was_rejected",
                                v0=(request["requester_id"]),
                                v1=(type_name),
                            )
                        ),
                        color=discord.Color.from_rgb(231, 76, 60),
                    )
                    await channel.send(embed=notify_embed)
            except Exception:
                pass
