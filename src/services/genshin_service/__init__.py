"""Miyoushe and HoYoLAB service: accounts, the encryption key and the game lookups."""

import copy
import json
import os
from pathlib import Path
import threading
from typing import Any, Optional

from cryptography.fernet import Fernet
from dotenv import dotenv_values
from dotenv import set_key
import genshin

from src.services.genshin_service.challenges import ChallengeLookups
from src.services.genshin_service.daily import DailyLookups
from src.services.genshin_service.records import RecordLookups
from src.services.genshin_service.signin import SignIn
from src.utils.document_store import open_document
from src.utils.document_store import read_document
from src.utils.document_store import write_document
from src.utils.i18n import current_lang
from src.utils.i18n import text as tx
from src.utils.storage_worker import run_storage

_DATA_FILE = "data/storage/genshin_accounts.json"


_SIGNIN_LOG_FILE = "data/storage/genshin_signin_log.json"


# The .env at the root of the checkout, where the encryption key is kept.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class GenshinService(
    DailyLookups,
    RecordLookups,
    ChallengeLookups,
    SignIn,
):
    """Miyoushe and HoYoLAB account management, data fetching and automatic daily check-in."""

    def __init__(self) -> None:
        self._accounts_lock = threading.RLock()
        self._key = self._get_encryption_key()
        self._fernet = Fernet(self._key)
        self._accounts: dict[Any, Any] = self._load_accounts()

    def _get_encryption_key(self) -> bytes:
        """Reuse an existing key first; a new key is used only once it has been saved."""
        env_path = str(ENV_FILE)
        key_str = os.getenv("GENSHIN_ENCRYPTION_KEY")
        if key_str:
            return key_str.encode()

        # Does not depend on the caller having run load_dotenv, and expands no other environment variables.
        try:
            with open(env_path, encoding="utf-8") as stream:
                key_str = dotenv_values(stream=stream, interpolate=False).get(
                    "GENSHIN_ENCRYPTION_KEY"
                )
        except FileNotFoundError:
            key_str = None

        if key_str:
            # Publish to the process environment only after validating; an invalid setting must not trigger an automatic key change.
            Fernet(key_str.encode())
        else:
            # Existing ciphertext cannot be recovered with a new key; failing to read the data does not mean there are no accounts.
            try:
                with open_document(_DATA_FILE, encoding="utf-8") as stream:
                    accounts = json.load(stream)
            except FileNotFoundError:
                accounts = {}
            except (OSError, ValueError) as exc:
                raise RuntimeError(
                    tx("genshin_service.could_not_verify_existing_account_data")
                ) from exc
            if accounts != {}:
                raise RuntimeError(
                    tx("genshin_service.existing_account_data_found_but_genshin")
                )
            key_str = Fernet.generate_key().decode()
            self._write_key_to_env(env_path, key_str)

        os.environ["GENSHIN_ENCRYPTION_KEY"] = key_str
        return key_str.encode()

    def _write_key_to_env(self, env_path: str, key_str: str) -> None:
        """Replace .env atomically through a temporary file; stop the service from starting if saving fails."""
        try:
            saved, _, _ = set_key(
                env_path, "GENSHIN_ENCRYPTION_KEY", key_str, encoding="utf-8"
            )
            if saved is not True:
                raise OSError("Key persistence was not confirmed")
        except OSError as exc:
            raise RuntimeError(
                tx("genshin_service.could_not_save_genshin_encryption_key")
            ) from exc

    def _load_accounts(self) -> dict[Any, Any]:
        try:
            accounts = read_document(_DATA_FILE)
        except FileNotFoundError:
            return {}
        if not isinstance(accounts, dict):
            raise TypeError("Account storage must be an object")
        return accounts

    def _save_accounts(self, accounts=None) -> None:
        """Persist the proposed snapshot before publishing it to readers."""
        with open_document(_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(
                self._accounts if accounts is None else accounts,
                f,
                ensure_ascii=False,
                indent=2,
            )

    def _update_account(self, user_key, update):
        with self._accounts_lock:
            accounts = copy.deepcopy(self._accounts)
            if not update(accounts, user_key):
                return False
            self._save_accounts(accounts)
            self._accounts = accounts
            return True

    def _bind_verified_account(self, user_key, account):
        def update(accounts, key):
            accounts[key] = account
            return True

        return self._update_account(user_key, update)

    def get_last_signin_date(self) -> str:
        try:
            data = read_document(_SIGNIN_LOG_FILE)
        except FileNotFoundError:
            return ""
        if not isinstance(data, dict):
            raise TypeError("Signin storage must be an object")
        result = data.get("last_run_date", "")
        if not isinstance(result, str):
            raise TypeError("Signin date must be a string")
        return result

    def save_last_signin_date(self, date_str: str) -> None:
        try:
            data = read_document(_SIGNIN_LOG_FILE)
        except FileNotFoundError:
            data = {}
        if not isinstance(data, dict):
            raise TypeError("Signin storage must be an object")
        data["last_run_date"] = date_str
        write_document(_SIGNIN_LOG_FILE, data)

    def encrypt_cookie(self, cookie: str) -> str:
        """Encrypt a cookie."""
        return self._fernet.encrypt(cookie.strip().encode()).decode()

    def decrypt_cookie(self, encrypted_cookie: str) -> str:
        """Decrypt a cookie."""
        return self._fernet.decrypt(encrypted_cookie.encode()).decode()

    def get_client(self, discord_user_id: int) -> genshin.Client:
        """Set up and return a genshin.Client for a Discord user."""
        user_data = self._accounts.get(str(discord_user_id))
        if not user_data:
            raise ValueError(
                tx("genshin_service.no_hoyolab_miyoushe_account_is_linked")
            )

        cookie = self.decrypt_cookie(user_data["encrypted_cookie"])
        region_str = user_data.get("region", "global")
        region = (
            genshin.Region.CHINESE if region_str == "cn" else genshin.Region.OVERSEAS
        )

        client = genshin.Client(
            cookies=cookie,
            region=region,
            lang="en-us" if current_lang() == "en" else "zh-tw",
        )
        return client

    def get_bound_user(self, discord_user_id: int) -> Optional[dict[Any, Any]]:
        """The settings of a linked user."""
        return copy.deepcopy(self._accounts.get(str(discord_user_id)))

    def get_all_bound_users(self) -> dict[Any, Any]:
        """Every linked user."""
        return copy.deepcopy(self._accounts)

    async def bind_account(
        self, discord_user_id: int, cookie: str, region_str: str
    ) -> list[dict[Any, Any]]:
        """Validate a cookie and link it."""
        region = (
            genshin.Region.CHINESE if region_str == "cn" else genshin.Region.OVERSEAS
        )
        client = genshin.Client(
            cookies=cookie,
            region=region,
            lang="en-us" if current_lang() == "en" else "zh-tw",
        )

        try:
            # Fetch the linked game accounts to validate the cookie
            accounts = await client.get_game_accounts()
        except genshin.errors.InvalidCookies:
            raise ValueError(tx("genshin_service.the_supplied_cookie_is_invalid_or"))
        except Exception as e:
            raise ValueError(
                tx("genshin_service.cookie_verification_failed", v0=(str(e)))
            )

        game_accounts = []
        for acc in accounts:
            game_accounts.append(
                {
                    "game_biz": acc.game_biz,
                    "uid": acc.uid,
                    "nickname": acc.nickname,
                    "level": acc.level,
                    "server": acc.server,
                    "server_name": acc.server_name,
                }
            )

        encrypted_cookie = self.encrypt_cookie(cookie)
        account = {
            "encrypted_cookie": encrypted_cookie,
            "region": region_str,
            "auto_sign_in": True,
            "game_accounts": game_accounts,
        }
        await run_storage(self._bind_verified_account, str(discord_user_id), account)
        return game_accounts

    def unbind_account(self, discord_user_id: int) -> bool:
        """Unlink the account."""

        def update(accounts, key):
            if key not in accounts:
                return False
            del accounts[key]
            return True

        return self._update_account(str(discord_user_id), update)

    def toggle_auto_sign_in(self, discord_user_id: int, enable: bool) -> bool:
        """Turn automatic daily check-in on or off."""

        def update(accounts, key):
            if key not in accounts:
                return False
            accounts[key]["auto_sign_in"] = enable
            return True

        return self._update_account(str(discord_user_id), update)

    # ── Business API ──────────────────────────────────────────────────

    def _pick_uid(
        self, discord_user_id: int, game_str: str, uid: Optional[int] = None
    ) -> int:
        """A UID the member has linked themselves: the game's first when none is given; a given one must be theirs."""
        user_data = self._accounts.get(str(discord_user_id)) or {}
        uids = [
            int(acc["uid"])
            for acc in user_data.get("game_accounts", [])
            if self.map_game_biz_to_str(acc["game_biz"]) == game_str
        ]
        if uid is None and uids:
            return uids[0]
        if uid is not None and int(uid) in uids:
            return int(uid)
        raise ValueError(
            tx("genshin_service.no_linked_account_was_found", v0=(game_str))
        )

    def map_game_biz_to_str(self, game_biz: str) -> str:
        """Map a game_biz to the internal game name."""
        game_biz = game_biz.lower()
        if "hk4e" in game_biz:
            return "genshin"
        elif "hkrpg" in game_biz:
            return "starrail"
        elif "nap" in game_biz:
            return "zzz"
        elif "bh3" in game_biz:
            return "honkai"
        elif "nxx" in game_biz:
            return "tot"
        return "unknown"

    def _get_game_enum(self, game_str: str) -> genshin.types.Game:
        """Map a game string to the genshin.types.Game enum."""
        mapping = {
            "genshin": genshin.types.Game.GENSHIN,
            "starrail": genshin.types.Game.STARRAIL,
            "zzz": genshin.types.Game.ZZZ,
            "honkai": genshin.types.Game.HONKAI,
            "tot": genshin.types.Game.TOT,
        }
        return mapping.get(game_str, genshin.types.Game.GENSHIN)

    def _format_transformer_time(self, recovery_time: Any) -> str:
        """Format the Parametric Transformer's time."""
        if not recovery_time:
            return tx("genshin_service.ready")

        if hasattr(recovery_time, "total_seconds"):
            seconds = int(recovery_time.total_seconds())
        elif hasattr(recovery_time, "value"):
            seconds = int(recovery_time.value)
        else:
            try:
                seconds = int(recovery_time)
            except Exception:
                return str(recovery_time)

        if seconds <= 0:
            return tx("genshin_service.ready")

        days = seconds // 86400
        hours = (seconds % 86400) // 3600
        minutes = (seconds % 3600) // 60

        parts = []
        if days > 0:
            parts.append(tx("genshin_service.d", v0=(days)))
        if hours > 0:
            parts.append(tx("genshin_service.h", v0=(hours)))
        if minutes > 0:
            parts.append(tx("genshin_service.m", v0=(minutes)))

        return "".join(parts) + tx("genshin_service.until_ready")

    def _timedelta_to_seconds(self, td: Any) -> int:
        """Convert a timedelta or an integer time to seconds safely."""
        if not td:
            return 0
        if hasattr(td, "total_seconds"):
            return int(td.total_seconds())
        try:
            return int(td)
        except Exception:
            return 0


__all__ = [
    "GenshinService",
]
