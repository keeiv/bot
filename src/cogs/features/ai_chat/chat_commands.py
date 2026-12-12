"""/ai commands: choosing a character, chatting, drawing and forgetting."""

import io
import logging
from typing import Any

import discord
from discord import app_commands

from src.cogs.features.ai_chat.context import AVATARS
from src.cogs.features.ai_chat.context import COLORS
from src.cogs.features.ai_chat.context import fit_image
from src.cogs.features.ai_chat.context import NAMES
from src.cogs.features.ai_chat.context import NO_MENTIONS
from src.cogs.features.ai_chat.groups import ai_group
from src.services.ai_chat_service import MAX_MESSAGE
from src.services.ai_chat_service import Reply
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_blocking
from src.utils.storage_worker import run_storage

logger = logging.getLogger(__name__)


class ChatCommands:
    """Choose, chat, image and forget."""

    @ai_group.command(
        name="choose",
        description="Pick who answers you: Sonnet (Claude) or Dawn (GPT)",
    )
    @app_commands.describe(character="Who should answer you")
    @app_commands.choices(
        character=[
            app_commands.Choice(name="Sonnet (Claude)", value="claude"),
            app_commands.Choice(name="Dawn (GPT)", value="gpt"),
        ]
    )
    @localized("interaction")
    async def choose(
        self,
        interaction: discord.Interaction,
        character: app_commands.Choice[str],
    ) -> None:
        """Choose the character that answers you."""
        provider = character.value
        await interaction.response.defer(ephemeral=True)
        try:
            await run_storage(self.service.choose, interaction.user.id, provider)
        except Exception:
            logger.exception("Could not save the AI chat choice")
            await interaction.followup.send(tx("ai_chat.maintenance"), ephemeral=True)
            return
        embed = discord.Embed(
            title=tx("ai_chat.chosen", v0=(tx(f"ai_chat.name_{provider}"))),
            description=tx(f"ai_chat.intro_{provider}"),
            color=COLORS[provider],
        )
        embed.set_footer(text=tx("ai_chat.how_to_talk"))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @ai_group.command(name="chat", description="Talk to the AI character you picked")
    @app_commands.describe(message="What you want to say")
    @localized("interaction")
    async def chat(
        self,
        interaction: discord.Interaction,
        message: app_commands.Range[str, 1, MAX_MESSAGE],
    ) -> None:
        """Chat with the chosen character (the reply is in an embed)."""
        await interaction.response.defer(thinking=True)

        async def deliver(reply: Reply) -> None:
            await interaction.followup.send(**(await self.boxed(reply, interaction)))

        notice = await self.ask(interaction.user.id, message, deliver)
        if notice:  # busy, unavailable, no allowance or no character
            await interaction.followup.send(notice)

    @ai_group.command(name="image", description="Ask Dawn to draw a picture")
    @app_commands.describe(prompt="What to draw")
    @localized("interaction")
    async def image(
        self,
        interaction: discord.Interaction,
        prompt: app_commands.Range[str, 1, MAX_MESSAGE],
    ) -> None:
        """Ask Dawn for a picture (only GPT can draw, whichever character is chosen)."""
        await interaction.response.defer(thinking=True)

        async def deliver(reply: Reply) -> None:
            await interaction.followup.send(**(await self.boxed(reply, interaction)))

        notice = await self.ask_drawing(interaction.user.id, prompt, deliver)
        if notice:
            await interaction.followup.send(notice)

    async def boxed(self, reply: Reply, interaction: Any = None) -> dict[str, Any]:
        """A reply as an embed: the character's name and avatar, the text, the model line."""
        files = [discord.File(AVATARS[reply.provider], filename="avatar.png")]
        embed = discord.Embed(
            description=f"{reply.text}\n{reply.signature}".strip(),
            color=COLORS[reply.provider],
        )
        embed.set_author(name=NAMES[reply.provider], icon_url="attachment://avatar.png")
        if reply.drawings:
            # Within what this interaction may upload (Discord's own limit, with room
            # for the avatar), so a paid-for drawing is never refused at the door.
            limit = int(getattr(interaction, "filesize_limit", 0) or 10 * 1024 * 1024)
            # Decoding and re-encoding a large image is slow: never on the event loop.
            data, name = await run_blocking(
                fit_image, reply.drawings[0], limit - 512 * 1024
            )
            files.append(discord.File(io.BytesIO(data), filename=name))
            embed.set_image(url=f"attachment://{name}")
        return {"embed": embed, "files": files, "allowed_mentions": NO_MENTIONS}

    @ai_group.command(
        name="forget", description="Clear what the AI remembers of your conversation"
    )
    @localized("interaction")
    async def forget(self, interaction: discord.Interaction) -> None:
        """Clear the conversation memory."""
        self.service.forget(interaction.user.id)
        await interaction.response.send_message(tx("ai_chat.forgotten"), ephemeral=True)
