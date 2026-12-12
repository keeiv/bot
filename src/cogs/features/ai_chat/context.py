"""The characters' names and pictures, and reading a channel as context for a reply."""

from datetime import timedelta
from datetime import timezone
import io
from pathlib import Path
import re
from typing import Awaitable, Callable, Optional, Union

import discord
from PIL import Image

from src.services.ai_chat_service import Reply
from src.services.ai_cli import CLAUDE
from src.services.ai_cli import GPT

# The stand-ins: names and avatars (the avatars were drawn by the project owner)
ASSETS = Path(__file__).resolve().parents[4] / "assets" / "ai"
NAMES = {CLAUDE: "Sonnet", GPT: "Dawn"}
AVATARS = {CLAUDE: ASSETS / "sonnet.png", GPT: ASSETS / "dawn.png"}
# Sonnet in her amber orange, Dawn in her lavender
COLORS = {
    CLAUDE: discord.Color.from_rgb(224, 122, 62),
    GPT: discord.Color.from_rgb(150, 130, 230),
}
NO_MENTIONS = discord.AllowedMentions.none()
# ">>>claude ..." and ">>>codex ...": the developers' model switch.
DEV_COMMAND = re.compile(r"^>>>(claude|codex)(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
DEV_PROVIDER = {"claude": CLAUDE, "codex": GPT}

# What an @BOT. answer sees of the channel: the latest messages before it.
CONTEXT_MESSAGES = 50
MAX_CONTEXT = 6000  # characters, the newest kept
MAX_CONTEXT_LINE = 300
TZ_OFFSET = timezone(timedelta(hours=8))

Hookable = Union[discord.TextChannel, discord.VoiceChannel, discord.ForumChannel]
Deliver = Callable[[Reply], Awaitable[None]]


def context_line(message: discord.Message) -> Optional[str]:
    """``[21:04] name → target: content`` for one channel message; None for an empty one."""
    lines = [
        line
        for line in message.clean_content.splitlines()
        if not line.startswith("-# ")
    ]  # not the model line under the characters' replies
    text = " ".join(" ".join(lines).split())
    if not text and message.embeds:
        embed = message.embeds[0]
        text = " ".join(f"{embed.title or ''} {embed.description or ''}".split())
    extras = []
    if message.attachments:
        extras.append(f"[{len(message.attachments)} attachment(s)]")
    if message.stickers:
        extras.append("[sticker]")
    if not text and not extras:
        return None
    name = " ".join(message.author.display_name.split())[:40]
    if message.author.bot:
        name += " (bot)"
    reference = message.reference.resolved if message.reference else None
    if isinstance(reference, discord.Message):
        name += " → " + " ".join(reference.author.display_name.split())[:40]
    when = message.created_at.astimezone(TZ_OFFSET).strftime("%H:%M")
    body = " ".join(part for part in (text[:MAX_CONTEXT_LINE], *extras) if part)
    return f"[{when}] {name}: {body}"


def fit_image(data: bytes, limit: int) -> tuple[bytes, str]:
    """The drawing as a PNG if it fits ``limit`` bytes, else a JPEG shrunk until it does."""
    if len(data) <= limit:
        return data, "drawing.png"
    with Image.open(io.BytesIO(data)) as opened:
        picture = opened.convert("RGB")
    quality = 90
    while True:
        out = io.BytesIO()
        picture.save(out, format="JPEG", quality=quality, optimize=True)
        if out.tell() <= limit or min(picture.size) <= 256:
            return out.getvalue(), "drawing.jpg"
        if quality > 70:
            quality -= 10
        else:
            picture = picture.resize(
                (int(picture.width * 0.8), int(picture.height * 0.8)),
                Image.Resampling.LANCZOS,
            )
