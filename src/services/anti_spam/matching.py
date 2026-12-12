"""Telling whether two messages say the same thing."""

from dataclasses import dataclass
from dataclasses import field
from functools import lru_cache
from typing import Iterable, Tuple
import unicodedata

from src.services.anti_spam.constants import _INVISIBLE_RE
from src.services.anti_spam.constants import _RUN_RE
from src.services.anti_spam.constants import _SPACE_RE
from src.services.anti_spam.constants import SIGNATURE_LIMIT
from src.services.anti_spam.constants import SIMILAR_MIN_LENGTH
from src.services.anti_spam.constants import SIMILAR_RATIO


@dataclass
class Evidence:
    """What a detection found besides the message itself."""

    # (channel_id, message_id) to remove, in any channel
    messages: set[Tuple[int, int]] = field(default_factory=set)
    # other members taking part (a coordinated wave, the accounts of a raid)
    users: set[int] = field(default_factory=set)
    # a join wave was just detected (rather than one new account during a raid)
    wave: bool = False


def message_signature(
    content: str, attachments: Iterable[str] = (), stickers: Iterable[str] = ()
) -> str:
    """Text reduced to what a spammer cannot vary cheaply, plus file and sticker marks."""
    text = unicodedata.normalize("NFKC", content or "").casefold()
    text = _INVISIBLE_RE.sub("", text)
    text = _SPACE_RE.sub(" ", text).strip()
    text = _RUN_RE.sub(r"\1\1\1", text)[:SIGNATURE_LIMIT]
    marks = [f"[file:{a}]" for a in attachments] + [f"[sticker:{s}]" for s in stickers]
    return " ".join([text, *marks]).strip()


@lru_cache(maxsize=4096)
def _trigrams(text: str) -> frozenset[str]:
    return frozenset(text[i : i + 3] for i in range(len(text) - 2))


def is_similar(a: str, b: str) -> bool:
    """Same text, or long enough and sharing most three-letter pieces (linear time)."""
    if a == b:
        return bool(a)
    # Lengths first: most pairs differ too much to need a closer look.
    shorter, longer = len(a), len(b)
    if shorter > longer:
        shorter, longer = longer, shorter
    if shorter < SIMILAR_MIN_LENGTH or shorter / longer < SIMILAR_RATIO:
        return False
    if "[file:" in a + b or "[sticker:" in a + b:
        return False  # a file's name and size say nothing about its content
    x, y = _trigrams(a), _trigrams(b)
    return 2 * len(x & y) / (len(x) + len(y)) >= SIMILAR_RATIO
