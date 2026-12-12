"""AI chat: the cog, the /mhy links it keeps fresh, and answering @BOT. messages."""

import logging
import re

import discord
from discord.ext import commands
from discord.ext import tasks

from src.cogs.features.ai_chat.asking import Asking
from src.cogs.features.ai_chat.chat_commands import ChatCommands
from src.cogs.features.ai_chat.context import DEV_COMMAND
from src.cogs.features.ai_chat.context import DEV_PROVIDER
from src.cogs.features.ai_chat.context import NO_MENTIONS
from src.cogs.features.ai_chat.delivery import Delivery
from src.cogs.features.ai_chat.developer import DeveloperCommands
from src.cogs.features.ai_chat.groups import ai_group
from src.services.ai_chat_service import AiChatService
from src.services.ai_chat_service import MAX_MESSAGE
from src.services.ai_chat_service import Reply
from src.services.ai_game_profile import GameProfiles
from src.services.ai_game_profile import REFRESH_MINUTES
from src.utils.lang_context import localized

logger = logging.getLogger(__name__)


class AiChat(
    ChatCommands,
    Asking,
    DeveloperCommands,
    Delivery,
    commands.Cog,
):
    """AI chat: Sonnet (Claude) or Dawn (GPT), one chosen by each member."""

    # The parts add their commands to these groups.
    ai_group = ai_group

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.service = AiChatService()
        # (channel id, provider) -> the character's webhook in that channel
        self.webhooks: dict[tuple[int, str], discord.Webhook] = {}
        # What an @BOT. answer may know of the member's /mhy links.
        self.profiles = GameProfiles(
            lambda: getattr(self.bot.get_cog("GenshinCog"), "service", None)
        )
        # Let the control panel show which models are installed right away.
        self.service.cli.report_installed()
        self.refresh_profiles.start()

    async def cog_unload(self) -> None:
        self.refresh_profiles.cancel()

    # ── the members' /mhy links, kept fresh for @BOT. ─────────────────
    @tasks.loop(minutes=REFRESH_MINUTES)
    async def refresh_profiles(self) -> None:
        """Re-read every linked miHoYo account in the background, so newer data is at hand when HoYoLAB cannot be read for a moment."""
        await self.bot.wait_until_ready()
        try:
            await self.profiles.refresh_all()
        except Exception:
            logger.exception("Could not refresh the HoYoLAB profiles")

    @commands.Cog.listener()
    async def on_mhy_bound(self, user_id: int) -> None:
        """Read a newly linked or re-linked account at once."""
        try:
            await self.profiles.refresh(user_id)
        except Exception:
            logger.exception("Could not read a new HoYoLAB link for the AI")

    @commands.Cog.listener()
    async def on_mhy_unbound(self, user_id: int) -> None:
        self.profiles.forget(user_id)

    # ── @BOT. message: the character answers in person ────────────────
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """When someone mentions @BOT., their chosen character answers through a stand-in (webhook); >>>claude and >>>codex switch models."""
        me = self.bot.user
        if me is None or message.author.bot or message.webhook_id is not None:
            return
        command = DEV_COMMAND.match(message.content.strip())
        if command:
            await self.switch_model(
                message, DEV_PROVIDER[command.group(1).lower()], command.group(2) or ""
            )
            return
        if message.guild is None:
            return
        # Only a real @BOT. in the text counts, not the ping of a reply.
        mention = re.compile(rf"<@!?{me.id}>")
        if not mention.search(message.content):
            return
        text = mention.sub("", message.content).strip()
        if not text:
            return
        blacklist = getattr(self.bot, "blacklist_manager", None)
        if blacklist is not None and await blacklist.check(message.author.id):
            return
        await self.answer_mention(message, text[:MAX_MESSAGE])

    @localized("message")
    async def answer_mention(self, message: discord.Message, text: str) -> None:
        """Answer one @BOT. message: plain text, no embed."""

        async def deliver(reply: Reply) -> None:
            content = f"{reply.text}\n{reply.signature}"
            if not await self.send_as(message.channel, reply.provider, content):
                # No webhook allowed here: the bot answers in its own name instead,
                # still in the channel if the member deleted their message meanwhile.
                await message.channel.send(
                    content,
                    reference=message.to_reference(fail_if_not_exists=False),
                    mention_author=False,
                    allowed_mentions=NO_MENTIONS,
                )

        async with message.channel.typing():
            notice = await self.ask(message.author.id, text, deliver, mention=message)
        if notice:
            await message.reply(notice, mention_author=False)


async def setup(bot: commands.Bot) -> None:
    """Load the cog."""
    await bot.add_cog(AiChat(bot))
