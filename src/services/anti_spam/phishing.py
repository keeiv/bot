"""Recognising links that imitate Discord or Steam."""

import difflib
import re
from typing import Iterable, Optional
import unicodedata
from urllib.parse import urlsplit

# ── Malicious links ───────────────────────────────────────────────
# Domains of the brands phishing copies, and well-known sites that carry the name.
OFFICIAL_DOMAINS = frozenset(
    {
        "discord.com",
        "discord.gg",
        "discord.gift",
        "discord.new",
        "discord.media",
        "discord.dev",
        "discord.design",
        "discord.co",
        "discordapp.com",
        "discordapp.net",
        "discordstatus.com",
        "discordmerch.com",
        "discord.js.org",
        "discordpy.readthedocs.io",
        "dis.gd",
        "steampowered.com",
        "steamcommunity.com",
        "steamstatic.com",
        "steamdeck.com",
        "steamchina.com",
    }
)
# Link shorteners: free Nitro bait hides its address behind them.
SHORTENERS = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "is.gd",
        "cutt.ly",
        "shorturl.at",
        "rb.gy",
        "t.ly",
        "goo.su",
        "rebrand.ly",
        "s.id",
        "ow.ly",
        "v.gd",
        "reurl.cc",
        "lihi.cc",
        "pse.is",
    }
)
# A name that always means the brand; any other domain carrying it is a copy.
STRICT_BRANDS = ("steamcommunity", "steampowered")
# A name that also appears in honest sites (bot lists, docs), so it needs a lure too.
LOOSE_BRANDS = ("discord", "discordapp")
LURE_WORDS = (
    "gift",
    "nitro",
    "free",
    "promo",
    "claim",
    "drop",
    "give",
    "reward",
    "bonus",
    "verify",
    "login",
    "auth",
    "airdrop",
    "event",
)
# Digits and look-alike letters (Cyrillic, Greek) folded to the Latin they imitate.
_SKELETON = str.maketrans(
    {
        "0": "o",
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "@": "a",
        "$": "s",
        "а": "a",
        "е": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "і": "i",
        "ԁ": "d",
        "ѕ": "s",
        "ο": "o",
        "ι": "i",
        "κ": "k",
        "l": "i",  # dlscord
        "|": "i",
    }
)
# Words that make a domain's own name bait; ordinary ones like auth or login are not.
BAIT_WORDS = ("nitro", "gift", "airdrop", "freegame", "giveaway")
LURE_TEXT_RE = re.compile(
    r"(free|免費|claim|領取|送).{0,24}nitro|nitro.{0,24}(free|免費|gift|禮物|贈送)"
    r"|steam.{0,16}(gift|禮物|禮品卡|giveaway)",
    re.IGNORECASE | re.DOTALL,
)


def link_host(url: str) -> str:
    """The host of a link, lower case, with IDN labels decoded and no "www.".

    A backslash counts as a slash, as it does in browsers, so a backslash before
    "@discord.com" cannot pass evil.example off as discord.com.
    """
    try:
        host = urlsplit(url.replace("\\", "/")).hostname or ""
    except ValueError:
        return ""
    labels = []
    for label in host.rstrip(".").split("."):
        if label.startswith("xn--"):
            try:
                label = label.encode("ascii").decode("idna")
            except UnicodeError:
                pass
        labels.append(label)
    host = unicodedata.normalize("NFKC", ".".join(labels)).casefold()
    return host[4:] if host.startswith("www.") else host


def domain_listed(host: str, domains: Iterable[str]) -> bool:
    """Whether host is one of the domains or under one of them."""
    return any(host == d or host.endswith("." + d) for d in domains)


def _one_letter_apart(a: str, b: str) -> bool:
    """Whether one letter more or less turns a into b (disscord, dscord)."""
    if abs(len(a) - len(b)) != 1:
        return False
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    return any(longer[:i] + longer[i + 1 :] == shorter for i in range(len(longer)))


def lookalike_brand(host: str) -> Optional[str]:
    """The brand a host imitates, or None; official hosts imitate nothing.

    Swapped letters, one letter too many or too few, digits and look-alike
    letters count; a different real word ("discard") does not.
    """
    if not host or domain_listed(host, OFFICIAL_DOMAINS):
        return None
    words = [w for w in re.split(r"[.\-_]", host) if w]
    lured = any(lure in host for lure in LURE_WORDS)
    for word in [*words, "".join(words[:-1])]:
        skeleton = word.translate(_SKELETON).replace("rn", "m").replace("vv", "w")
        for brand in STRICT_BRANDS + LOOSE_BRANDS:
            if brand in word:
                # the plain name: steam's always, discord's only next to a lure
                if brand in STRICT_BRANDS or lured:
                    return brand
                continue
            if brand in skeleton:
                return brand  # disc0rd, dіscord, dlscord: nobody honest spells it so
            if (len(skeleton) == len(brand) and sorted(skeleton) == sorted(brand)) or (
                _one_letter_apart(skeleton, brand)
            ):
                return brand  # discrod, dscord, disscord
            if (
                brand in STRICT_BRANDS
                and abs(len(skeleton) - len(brand)) <= 2
                and difflib.SequenceMatcher(None, skeleton, brand).ratio() >= 0.85
            ):
                return (
                    brand  # steamcommunlty, steamcomunity: long names, no honest twin
                )
    return None


def bait_named(host: str) -> bool:
    """Whether the domain's own name (not a subdomain like auth.) is bait."""
    labels = host.split(".")
    name = labels[-2] if len(labels) >= 2 else host
    return any(word in name for word in BAIT_WORDS)


def imitates(host: str) -> bool:
    """Whether a link's text shows an official or imitated Discord/Steam address."""
    return domain_listed(host, OFFICIAL_DOMAINS) or lookalike_brand(host) is not None
