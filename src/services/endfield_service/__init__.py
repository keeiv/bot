"""Arknights: Endfield profiles through Enka.Network and SKPORT.

A member can link just the UID from the game's profile menu: Enka.Network then
reads the public showcase (the business card and the operators the player chose
to show). Enka asks for a User-Agent and for each UID to be read again only after
the ``ttl`` it returns, so both are cached here. Its store files on GitHub name
the operators, weapons and gear sets.

A member can also link their SKPORT account token, which shows every operator
they own. The token is stored encrypted with the same key as the HoYoLAB cookies
and is only ever used for that member's own account.
"""

import asyncio
from datetime import datetime
from datetime import timezone
import json
import logging
import os
import time
from typing import Any, Callable, Optional

import aiohttp
from cryptography.fernet import Fernet
from cryptography.fernet import InvalidToken
from dotenv import dotenv_values

from src.services.endfield_service.constants import ACCOUNT_CACHE_LIMIT
from src.services.endfield_service.constants import ACCOUNT_SECONDS
from src.services.endfield_service.constants import API
from src.services.endfield_service.constants import BINDINGS
from src.services.endfield_service.constants import CACHE_LIMIT
from src.services.endfield_service.constants import ELEMENTS
from src.services.endfield_service.constants import GEAR_SLOTS
from src.services.endfield_service.constants import LOGIN_SECONDS
from src.services.endfield_service.constants import MAX_ROSTER
from src.services.endfield_service.constants import MIN_TTL
from src.services.endfield_service.constants import PROFESSIONS
from src.services.endfield_service.constants import REGIONS
from src.services.endfield_service.constants import SKILLS
from src.services.endfield_service.constants import SKPORT_ELEMENTS
from src.services.endfield_service.constants import SKPORT_PROFESSIONS
from src.services.endfield_service.constants import SKPORT_SKILLS
from src.services.endfield_service.constants import STORE
from src.services.endfield_service.constants import STORE_DIR
from src.services.endfield_service.constants import STORE_FILES
from src.services.endfield_service.constants import STORE_RETRY_SECONDS
from src.services.endfield_service.constants import STORE_SECONDS
from src.services.endfield_service.constants import TIMEOUT
from src.services.endfield_service.constants import UID_RE
from src.services.endfield_service.constants import USER_AGENT
from src.services.endfield_service.constants import WEAPON_TYPES
from src.services.endfield_service.describe import describe
from src.services.endfield_service.describe import describe_account
from src.services.endfield_service.models import Account
from src.services.endfield_service.models import EndfieldError
from src.services.endfield_service.models import Operator
from src.services.endfield_service.models import Profile
from src.services.endfield_service.models import Weapon
from src.services.endfield_service.store import _int
from src.services.endfield_service.store import parse
from src.services.endfield_service.store import parse_account
from src.services.endfield_service.store import Store
from src.services.skport_client import Login
from src.services.skport_client import parse_token
from src.services.skport_client import SkportClient
from src.services.skport_client import SkportError
from src.utils.document_store import read_document
from src.utils.document_store import write_document
from src.utils.storage_worker import run_storage

logger = logging.getLogger(__name__)


class EndfieldService:
    def __init__(
        self,
        session_factory: Callable[[], Any] = aiohttp.ClientSession,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.session_factory = session_factory
        self.clock = clock
        self._session: Any = None
        self._store: Optional[Store] = None
        self._store_at = 0.0
        self._store_lock = asyncio.Lock()
        # uid -> (fresh until, raw answer, read at)
        self._raw: dict[str, tuple[float, dict[str, Any], float]] = {}
        self._pending: dict[str, asyncio.Future] = {}
        self.skport = SkportClient(self._http, clock)
        # member -> (the stored token, credential good until, the login)
        self._logins: dict[int, tuple[str, float, Login]] = {}
        # member -> (the stored token, fresh until, card, read at, UID, name)
        self._cards: dict[int, tuple[str, float, dict[str, Any], float, str, str]] = {}
        # member -> [the lock, how many are using or waiting for it]
        self._account_locks: dict[int, list[Any]] = {}

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    def _http(self) -> Any:
        if self._session is None or getattr(self._session, "closed", False):
            self._session = self.session_factory(
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=TIMEOUT),
            )
        return self._session

    # ── links ─────────────────────────────────────────────────────────
    def _links(self) -> dict[str, dict[str, Any]]:
        try:
            raw = read_document(BINDINGS)
        except FileNotFoundError:
            return {}
        if not isinstance(raw, dict):
            raise TypeError("Endfield links must be an object")
        return raw

    def bind(self, user_id: int, uid: str) -> None:
        if not UID_RE.match(uid):
            raise EndfieldError("bad_uid")
        links = self._links()
        # Linking a UID by hand replaces any linked account: the two must agree.
        links[str(user_id)] = {
            "uid": uid,
            "bound_at": datetime.now(timezone.utc).isoformat(),
        }
        write_document(BINDINGS, links)
        self._forget_account(user_id)

    def unbind(self, user_id: int) -> bool:
        links = self._links()
        self._forget_account(user_id)
        if links.pop(str(user_id), None) is None:
            return False
        write_document(BINDINGS, links)
        return True

    def _forget_account(self, user_id: int) -> None:
        self._logins.pop(user_id, None)
        self._cards.pop(user_id, None)

    def link_snapshot(self, user_id: int) -> tuple[Optional[str], Optional[str]]:
        """The member's UID and a mark that changes with their link, read together."""
        link = self._links().get(str(user_id))
        if not link:
            return None, None
        uid = str(link.get("uid") or "")
        mark = f"{uid}:{link.get('token')}:{link.get('bound_at')}"
        return (uid if UID_RE.match(uid) else None), mark

    def has_account(self, user_id: int) -> bool:
        return bool((self._links().get(str(user_id)) or {}).get("token"))

    def _cipher(self) -> Fernet:
        """The key that protects the HoYoLAB cookies; it is created with /mhy."""
        key = os.getenv("GENSHIN_ENCRYPTION_KEY")
        if not key:
            try:
                with open(".env", encoding="utf-8") as stream:
                    key = dotenv_values(stream=stream, interpolate=False).get(
                        "GENSHIN_ENCRYPTION_KEY"
                    )
            except OSError:
                key = None
        if not key:
            raise EndfieldError("no_key")
        return Fernet(key.encode())

    def _store_token(self, user_id: int, uid: str, token: str) -> str:
        """Save the token encrypted; returns what was saved, the mark of this link."""
        stored = self._cipher().encrypt(token.encode()).decode()
        links = self._links()
        links[str(user_id)] = {
            "uid": uid,
            "token": stored,
            "bound_at": datetime.now(timezone.utc).isoformat(),
        }
        write_document(BINDINGS, links)
        return stored

    def _stored_token(self, user_id: int) -> Optional[str]:
        return (self._links().get(str(user_id)) or {}).get("token")

    def _open_token(self, stored: str) -> str:
        try:
            return self._cipher().decrypt(stored.encode()).decode()
        except InvalidToken:
            raise EndfieldError("bad_token") from None

    def bound_uid(self, user_id: int) -> Optional[str]:
        link = self._links().get(str(user_id))
        uid = str((link or {}).get("uid") or "")
        return uid if UID_RE.match(uid) else None

    # ── Enka.Network ──────────────────────────────────────────────────
    async def store(self) -> Store:
        """The name tables: from disk, refreshed from GitHub once a day."""
        async with self._store_lock:
            now = self.clock()
            if self._store is not None and now - self._store_at < STORE_SECONDS:
                return self._store
            tables = await asyncio.to_thread(self._read_store_files)
            age = await asyncio.to_thread(self._store_files_age)
            if tables is None or age > STORE_SECONDS:
                try:
                    tables = await self._download_store()
                    age = 0.0
                except Exception:
                    logger.warning(
                        "Could not download the Endfield store", exc_info=True
                    )
                    if tables is None:
                        raise EndfieldError("unavailable") from None
            self._store = Store(tables)
            # By the tables' real age, so loading old files does not make them new;
            # after a failed download, try again in an hour rather than on every read.
            self._store_at = now - min(age, STORE_SECONDS - STORE_RETRY_SECONDS)
            return self._store

    def _read_store_files(self) -> Optional[dict[str, Any]]:
        tables = {}
        for name in STORE_FILES:
            path = os.path.join(STORE_DIR, f"{name}.json")
            try:
                with open(path, encoding="utf-8") as f:
                    tables[name] = json.load(f)
            except (OSError, ValueError):
                return None
        return tables

    def _store_files_age(self) -> float:
        try:
            oldest = min(
                os.path.getmtime(os.path.join(STORE_DIR, f"{name}.json"))
                for name in STORE_FILES
            )
        except OSError:
            return float("inf")
        return time.time() - oldest

    async def _download_store(self) -> dict[str, Any]:
        tables = {}
        http = self._http()
        for name in STORE_FILES:
            async with http.get(STORE.format(name=name)) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"store {name}: HTTP {resp.status}")
                tables[name] = json.loads(await resp.text())
        await asyncio.to_thread(self._write_store_files, tables)
        return tables

    def _write_store_files(self, tables: dict[str, Any]) -> None:
        os.makedirs(STORE_DIR, exist_ok=True)
        for name, table in tables.items():
            path = os.path.join(STORE_DIR, f"{name}.json")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(table, f, ensure_ascii=False)
            os.replace(path + ".tmp", path)

    async def raw(self, uid: str) -> tuple[dict[str, Any], float]:
        """Enka's answer for a UID and when it was read; cached until its ttl.

        When Enka is busy or down, the last good answer is used (its read time
        shows how old it is); a wrong or unknown UID is never covered up.
        """
        if not UID_RE.match(uid):
            raise EndfieldError("bad_uid")
        cached = self._raw.get(uid)
        now = self.clock()
        if cached and cached[0] > now:
            return cached[1], cached[2]
        pending = self._pending.get(uid)
        if pending is None:
            if cached is None and not self._room_for_one(now):
                # Dropping a live entry would ask Enka about that UID again before
                # its ttl; a new UID waits instead.
                raise EndfieldError("rate_limited")
            pending = asyncio.ensure_future(self._fetch(uid))
            self._pending[uid] = pending
            pending.add_done_callback(lambda _: self._pending.pop(uid, None))
        try:
            return await asyncio.shield(pending)
        except EndfieldError as error:
            if cached and error.code in ("maintenance", "rate_limited", "unavailable"):
                return cached[1], cached[2]
            if error.code in ("bad_uid", "not_found"):
                self._raw.pop(uid, None)  # that player is gone: never fall back to it
            raise

    def _room_for_one(self, now: float) -> bool:
        """Whether one more UID fits, once entries past their ttl are dropped."""
        if len(self._raw) + len(self._pending) < CACHE_LIMIT:
            return True
        for uid in [u for u, entry in self._raw.items() if entry[0] <= now]:
            del self._raw[uid]
        return len(self._raw) + len(self._pending) < CACHE_LIMIT

    async def _fetch(self, uid: str) -> tuple[dict[str, Any], float]:
        try:
            async with self._http().get(API.format(uid=uid)) as resp:
                status = resp.status
                body = await resp.text() if status == 200 else ""
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise EndfieldError("unavailable") from None
        if status != 200:
            raise EndfieldError(
                {
                    400: "bad_uid",
                    404: "not_found",
                    424: "maintenance",
                    429: "rate_limited",
                }.get(status, "unavailable")
            )
        try:
            data = json.loads(body)
        except ValueError:
            raise EndfieldError("unavailable") from None
        now = self.clock()
        ttl = max(MIN_TTL, _int(data.get("ttl")))
        self._raw[uid] = (now + ttl, data, now)
        return data, now

    # ── SKPORT ────────────────────────────────────────────────────────
    async def link_account(
        self, user_id: int, pasted: str, lang: str = "zh"
    ) -> Account:
        """Check a pasted account token against SKPORT, then keep it, encrypted."""
        try:
            token = parse_token(pasted)
            login = await self.skport.login(token)
            detail = await self.skport.detail(login)
        except SkportError as error:
            raise EndfieldError(error.code) from None
        if not UID_RE.match(login.role_id):
            raise EndfieldError("no_role")
        stored = await run_storage(self._store_token, user_id, login.role_id, token)
        now = self.clock()
        self._publish(user_id, stored, login, detail, now)
        return parse_account(
            detail, await self.store(), lang, login.role_id, login.nickname, now
        )

    def _publish(
        self,
        user_id: int,
        stored: str,
        login: Login,
        detail: dict[str, Any],
        now: float,
    ) -> tuple[str, float, dict[str, Any], float, str, str]:
        """Keep a read, tagged with the token it came from; returns it.

        The card carries its own UID and name, so nothing shown can come from two
        different links. The caller uses what is returned: a read older than the
        others may already have been dropped here.
        """
        held = self._logins.get(user_id)
        until = held[1] if held and held[0] == stored and held[2] is login else None
        card = (
            stored,
            now + ACCOUNT_SECONDS,
            detail,
            now,
            login.role_id,
            login.nickname,
        )
        self._logins[user_id] = (stored, until or now + LOGIN_SECONDS, login)
        self._cards[user_id] = card
        while len(self._cards) > ACCOUNT_CACHE_LIMIT:
            oldest = min(self._cards, key=lambda member: self._cards[member][3])
            self._forget_account(oldest)
        return card

    async def account(self, user_id: int, lang: str = "zh") -> Optional[Account]:
        """The member's own card; None when no token is linked.

        When SKPORT is unreachable, the last good read is used. A token SKPORT
        turned down raises ``bad_token``: the member has to link again.
        """
        stored = await run_storage(self._stored_token, user_id)
        if not stored:
            return None
        # One read per member at a time; messages sent meanwhile share it. The
        # entry goes with its last user, so idle members hold nothing here.
        entry = self._account_locks.setdefault(user_id, [asyncio.Lock(), 0])
        entry[1] += 1
        try:
            async with entry[0]:
                card = self._cards.get(user_id)
                usable = card if card and card[0] == stored else None
                if not usable or usable[1] <= self.clock():
                    read = None
                    try:
                        read = await self._read_card(user_id, stored)
                    except EndfieldError as error:
                        if not usable or error.code != "unavailable":
                            raise
                    # Unlinked or linked anew during the read: neither the new
                    # read nor the old card is theirs to see now.
                    if await run_storage(self._stored_token, user_id) != stored:
                        return None
                    if read:
                        usable = self._publish(user_id, stored, *read)
        finally:
            entry[1] -= 1
            if entry[1] == 0:
                self._account_locks.pop(user_id, None)
        return parse_account(
            usable[2], await self.store(), lang, usable[4], usable[5], usable[3]
        )

    async def _read_card(
        self, user_id: int, stored: str
    ) -> tuple[Login, dict[str, Any], float]:
        now = self.clock()
        cached = self._logins.get(user_id)
        fresh = cached if cached and cached[0] == stored and cached[1] > now else None
        try:
            for attempt in (fresh[2] if fresh else None, None):
                login = attempt or await self.skport.login(
                    await asyncio.to_thread(self._open_token, stored)
                )
                try:
                    return login, await self.skport.detail(login), now
                except SkportError as error:
                    # an old credential is the likely cause: once more with a new one
                    if attempt is None or error.code != "bad_token":
                        raise
        except SkportError as error:
            raise EndfieldError(error.code) from None
        raise EndfieldError("unavailable")

    async def profile(self, uid: str, lang: str = "zh") -> Profile:
        data, read_at = await self.raw(uid)
        return parse(data, await self.store(), lang, read_at)


__all__ = [
    "ACCOUNT_CACHE_LIMIT",
    "ACCOUNT_SECONDS",
    "API",
    "Account",
    "BINDINGS",
    "CACHE_LIMIT",
    "ELEMENTS",
    "EndfieldError",
    "EndfieldService",
    "GEAR_SLOTS",
    "LOGIN_SECONDS",
    "MAX_ROSTER",
    "MIN_TTL",
    "Operator",
    "PROFESSIONS",
    "Profile",
    "REGIONS",
    "SKILLS",
    "SKPORT_ELEMENTS",
    "SKPORT_PROFESSIONS",
    "SKPORT_SKILLS",
    "STORE",
    "STORE_DIR",
    "STORE_FILES",
    "STORE_RETRY_SECONDS",
    "STORE_SECONDS",
    "Store",
    "TIMEOUT",
    "UID_RE",
    "USER_AGENT",
    "WEAPON_TYPES",
    "Weapon",
    "describe",
    "describe_account",
    "parse",
    "parse_account",
]
