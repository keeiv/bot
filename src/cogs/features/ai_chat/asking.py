"""Asking the model: quota, game profiles, channel context and drawings."""

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import discord

from src.cogs.features.ai_chat.context import context_line
from src.cogs.features.ai_chat.context import CONTEXT_MESSAGES
from src.cogs.features.ai_chat.context import Deliver
from src.cogs.features.ai_chat.context import MAX_CONTEXT
from src.services.ai_chat_service import ChatBusy
from src.services.ai_chat_service import COST_DRAW
from src.services.ai_chat_service import MAX_CHAT_COST
from src.services.ai_chat_service import Reply
from src.services.ai_cli import AiCliError
from src.services.ai_cli import GPT
from src.services.ai_game_profile import FETCH_SECONDS
from src.services.endfield_service import describe as describe_endfield
from src.services.endfield_service import describe_account as describe_endfield_account
from src.services.endfield_service import EndfieldError
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_blocking
from src.utils.storage_worker import run_storage

logger = logging.getLogger(__name__)


class Asking:
    """Everything between a member's words and the model's answer."""

    def quota(self) -> Optional[Any]:
        """The file tools' allowance, which AI requests share; None when it is not up."""
        if "quota_service" in self.__dict__:
            return self.__dict__["quota_service"]
        tools = self.bot.get_cog("FileToolsCog")
        engine = getattr(tools, "engine", None)
        return getattr(engine, "quota", None)

    async def charged(
        self,
        user_id: int,
        hold: int,
        work: Callable[[], Awaitable[Reply]],
        deliver: Deliver,
    ) -> Optional[str]:
        """Hold ``hold`` points, run ``work``, deliver it, then charge what it cost.

        A failed model costs nothing. Once the model has answered the work is paid
        for, whatever the member does next (deleting their message, letting the
        interaction expire); only a send that fails on the bot's side (an upload too
        large, Discord's own errors) is refunded. Returns a message to show, or None.
        """
        quota = self.quota()
        if quota is None:
            logger.warning("AI chat has no allowance service")
            return tx("ai_chat.maintenance")
        job = await run_blocking(quota.ai_reserve, user_id, hold)
        if job is None:
            return tx("ai_chat.no_allowance", v0=(hold))
        cost = 0
        try:
            reply = await work()
            cost = reply.cost
            try:
                await deliver(reply)
            except discord.HTTPException as error:
                if error.status == 413 or error.status >= 500:
                    cost = 0
                raise
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                cost = 0  # the bot could not reach Discord at all
                raise
            return None
        finally:
            await run_blocking(quota.ai_settle, user_id, job, cost)

    async def ask(
        self,
        user_id: int,
        text: str,
        deliver: Deliver,
        mention: Optional[discord.Message] = None,
    ) -> Optional[str]:
        """Send the character's reply through ``deliver``; else the message to show.

        For an @BOT. (``mention``) the character also sees the member's linked
        HoYoLAB games, read now, and the channel's latest messages.
        """
        try:
            provider = await run_storage(self.service.choice, user_id)
            if provider is None:
                return tx("ai_chat.choose_first")
            model = await run_storage(self.service.model_for, user_id, provider)
            profile = channel = speaker = None
            if mention is not None:
                if self.service.busy(user_id):
                    raise ChatBusy()  # before reading HoYoLAB for a message that waits
                profile, channel = await asyncio.gather(
                    self.game_profile(user_id), self.channel_context(mention)
                )
                speaker = " ".join(mention.author.display_name.split())[:40]
            return await self.charged(
                user_id,
                MAX_CHAT_COST,
                lambda: self.service.reply(
                    user_id, text, provider, model, profile, channel, speaker
                ),
                deliver,
            )
        except ChatBusy:
            return tx("ai_chat.busy")
        except AiCliError as error:
            # Signed out, out of quota or timed out: the member only sees this.
            logger.warning("AI chat unavailable: %s", error)
            return tx("ai_chat.maintenance")
        except LookupError:
            return tx("ai_chat.choose_first")
        except Exception:
            # Storage down or anything unexpected: the member sees maintenance, the log the cause.
            logger.exception("AI chat failed")
            return tx("ai_chat.maintenance")

    async def game_profile(self, user_id: int) -> Optional[str]:
        """The member's linked games for the prompt: HoYoLAB and Endfield, read together.

        A part that cannot be read is left out (with a log line); None when neither can.
        """
        hoyolab, endfield = await asyncio.gather(
            self.profiles.snapshot(user_id),
            self.endfield_profile(user_id),
            return_exceptions=True,
        )
        parts = []
        for name, part in (("HoYoLAB", hoyolab), ("Endfield", endfield)):
            if isinstance(part, BaseException):
                logger.error(
                    "Could not read the %s profile for the AI",
                    name,
                    exc_info=(type(part), part, part.__traceback__),
                )
            elif part:
                parts.append(part)
        return "\n\n".join(parts) or None

    async def endfield_profile(self, user_id: int) -> Optional[str]:
        """The member's own Endfield data; None when unlinked or unreadable.

        Every operator with a linked account, else the public showcase.
        """
        service = getattr(self.bot.get_cog("EndfieldCog"), "service", None)
        if service is None:
            return None
        uid, mark = await run_storage(service.link_snapshot, user_id)
        if uid is None:
            return None
        text = None
        try:
            account = await asyncio.wait_for(
                service.account(user_id, "zh"), FETCH_SECONDS
            )
            if account is not None:
                text = describe_endfield_account(account, time.time())
        except (EndfieldError, asyncio.TimeoutError) as error:
            logger.info("Endfield account unreadable for %s: %s", user_id, error)
        if text is None:
            try:
                profile = await asyncio.wait_for(
                    service.profile(uid, "zh"), FETCH_SECONDS
                )
            except (EndfieldError, asyncio.TimeoutError) as error:
                logger.info("Endfield showcase unreadable for %s: %s", user_id, error)
                return None
            text = describe_endfield(profile, time.time())
        if (await run_storage(service.link_snapshot, user_id))[1] != mark:
            return None  # unlinked or linked anew while reading: this read is stale
        return text

    async def channel_context(self, message: discord.Message) -> Optional[str]:
        """The channel's latest messages before ``message``, oldest first; None if unreadable."""
        # Only what the member could scroll back to themselves: the bot's own
        # access must not let them read history the channel hides from them.
        try:
            allowed = message.channel.permissions_for(message.author)
        except (AttributeError, TypeError, ValueError):
            return None
        if not getattr(allowed, "read_message_history", False):
            return None
        lines = []
        try:
            async for earlier in message.channel.history(
                limit=CONTEXT_MESSAGES, before=message
            ):
                line = context_line(earlier)
                if line:
                    lines.append(line)  # newest first
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            return None  # no Read Message History here
        except Exception:
            logger.exception("Could not read the channel for the AI")
            return None
        kept, size = [], 0
        for line in lines:
            size += len(line) + 1
            if size > MAX_CONTEXT:
                break
            kept.append(line)
        return "\n".join(reversed(kept)) or None

    async def ask_drawing(
        self, user_id: int, prompt: str, deliver: Deliver
    ) -> Optional[str]:
        """Send Dawn's drawing through ``deliver``; else the message to show."""
        try:
            model = await run_storage(self.service.model_for, user_id, GPT)
            return await self.charged(
                user_id,
                COST_DRAW,
                lambda: self.service.draw(user_id, prompt, model),
                deliver,
            )
        except ChatBusy:
            return tx("ai_chat.busy")
        except AiCliError as error:
            logger.warning("AI drawing unavailable: %s", error)
            return tx("ai_chat.maintenance")
        except Exception:
            logger.exception("AI drawing failed")
            return tx("ai_chat.maintenance")
