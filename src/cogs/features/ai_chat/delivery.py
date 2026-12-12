"""Replying as the character through a webhook."""

import logging
from typing import Optional

import discord

from src.cogs.features.ai_chat.context import AVATARS
from src.cogs.features.ai_chat.context import Hookable
from src.cogs.features.ai_chat.context import NAMES
from src.cogs.features.ai_chat.context import NO_MENTIONS

logger = logging.getLogger(__name__)


class Delivery:
    """Sends a reply under the character's name and picture."""

    async def send_as(self, channel, provider: str, content: str) -> bool:
        """Post ``content`` as the character's webhook; False when that is not possible."""
        thread = channel if isinstance(channel, discord.Thread) else None
        target = channel.parent if thread is not None else channel
        if not isinstance(
            target, (discord.TextChannel, discord.VoiceChannel, discord.ForumChannel)
        ):
            logger.info("No AI webhook: channel type %s", type(target).__name__)
            return False
        if not target.permissions_for(target.guild.me).manage_webhooks:
            logger.warning(
                "No AI webhook: missing Manage Webhooks in #%s (%s) of %s",
                getattr(target, "name", "?"),
                target.id,
                target.guild.id,
            )
            return False
        for _ in range(2):  # a webhook deleted by someone is made again once
            try:
                webhook = await self.webhook(target, provider)
                if webhook is None:
                    return False
                if thread is not None:
                    await webhook.send(
                        content, allowed_mentions=NO_MENTIONS, thread=thread
                    )
                else:
                    await webhook.send(content, allowed_mentions=NO_MENTIONS)
                return True
            except discord.NotFound:
                self.webhooks.pop((target.id, provider), None)
            except discord.HTTPException:
                logger.warning("Could not post as %s", NAMES[provider], exc_info=True)
                return False
        return False

    async def webhook(
        self, channel: Hookable, provider: str
    ) -> Optional[discord.Webhook]:
        """The character's webhook in ``channel``, made on first use and reused."""
        key = (channel.id, provider)
        if key in self.webhooks:
            return self.webhooks[key]
        me = self.bot.user
        found = None
        for hook in await channel.webhooks():
            if (
                hook.name == NAMES[provider]
                and hook.user is not None
                and me is not None
                and hook.user.id == me.id
                and hook.token
            ):
                found = hook
                break
        if found is None:
            found = await channel.create_webhook(
                name=NAMES[provider],
                avatar=AVATARS[provider].read_bytes(),
                reason="AI chat character",
            )
        self.webhooks[key] = found
        return found
