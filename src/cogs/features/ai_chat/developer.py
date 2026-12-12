"""The developers' >>>claude and >>>codex commands."""

import logging

import discord

from src.cogs.features.ai_chat.context import NO_MENTIONS
from src.config.constants import DEVELOPER_IDS
from src.services.ai_chat_service import CATALOG
from src.services.ai_chat_service import model_label
from src.services.ai_cli import CLAUDE
from src.utils.i18n import text as tx
from src.utils.lang_context import localized
from src.utils.storage_worker import run_storage

logger = logging.getLogger(__name__)


class DeveloperCommands:
    """Switching and listing models."""

    # ── developers: >>>claude / >>>codex ──────────────────────────────
    @localized("message")
    async def switch_model(
        self, message: discord.Message, provider: str, argument: str
    ) -> None:
        """>>>codex [number] 1 (only yourself) or 2 (everyone), >>>codex reset, >>>codex (the list)."""
        if message.author.id not in DEVELOPER_IDS:
            await message.reply(
                tx("developer.denied_this_command_is_restricted_to"), delete_after=5
            )
            return
        name = "claude" if provider == CLAUDE else "codex"
        parts = argument.split()
        try:
            if not parts:
                text = await self.model_list(provider, name, message.author.id)
            elif parts == ["reset"]:
                await run_storage(self.service.reset_models, provider)
                text = tx(
                    "ai_chat.dev_reset",
                    v0=(name),
                    v1=(model_label(self.service.models[provider])),
                )
            elif len(parts) == 2 and parts[0].isdigit() and parts[1] in ("1", "2"):
                scope = "self" if parts[1] == "1" else "all"
                try:
                    model = await run_storage(
                        self.service.set_model,
                        provider,
                        int(parts[0]),
                        scope,
                        message.author.id,
                    )
                except ValueError:
                    text = tx("ai_chat.dev_bad_number", v0=(name))
                else:
                    key = (
                        "ai_chat.dev_set_self"
                        if scope == "self"
                        else "ai_chat.dev_set_all"
                    )
                    text = tx(key, v0=(name), v1=(model_label(model)))
            else:
                text = tx("ai_chat.dev_usage", v0=(name))
        except Exception:
            logger.exception("Could not switch the AI model")
            text = tx("ai_chat.maintenance")
        await message.reply(text, mention_author=False, allowed_mentions=NO_MENTIONS)

    async def model_list(self, provider: str, name: str, user_id: int) -> str:
        overrides = await run_storage(self.service.overrides, provider)
        mine = overrides["users"].get(str(user_id))
        lines = [tx("ai_chat.dev_list_title", v0=(name))]
        for number, (model, label) in enumerate(CATALOG[provider], start=1):
            marks = []
            if model == self.service.models[provider]:
                marks.append(tx("ai_chat.dev_mark_default"))
            if model == overrides["all"]:
                marks.append(tx("ai_chat.dev_mark_everyone"))
            if model == mine:
                marks.append(tx("ai_chat.dev_mark_you"))
            tail = f"  ← {'、'.join(marks)}" if marks else ""
            lines.append(f"`{number}` {label}{tail}")
        lines.append(tx("ai_chat.dev_usage", v0=(name)))
        return "\n".join(lines)
