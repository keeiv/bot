"""Every test uses temporary data and keys; connecting to real services is forbidden."""

import base64
import os
import socket

import pytest

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["STORAGE_BACKEND"] = "json"
os.environ["GENSHIN_ENCRYPTION_KEY"] = base64.urlsafe_b64encode(b"0" * 32).decode()
for credential in (
    "DISCORD_TOKEN",
    "BLACKLIST_API_KEY",
    "MORI_BLACK_TOKEN",
    "GITHUB_TOKEN",
    "API_KEY",
    "BOT_API_ENABLED",
    "BOT_API_SECRET",
):
    os.environ.pop(credential, None)


@pytest.fixture(autouse=True)
def isolate_services(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from src.services import language_service

    monkeypatch.setattr(language_service, "_service", None)
    # These two paths are absolute, so leaving the working directory is not enough.
    from src.services import blacklist_manager

    for name in ("LOCAL_BLACKLIST_FILE", "APPEALS_FILE"):
        monkeypatch.setattr(
            blacklist_manager,
            name,
            str(
                tmp_path
                / "data"
                / "storage"
                / os.path.basename(getattr(blacklist_manager, name))
            ),
        )
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def local_only(original):
        def connect(sock, address):
            if isinstance(address, tuple) and address[0] not in (
                "localhost",
                "127.0.0.1",
                "::1",
            ):
                raise RuntimeError("Tests cannot connect to external services")
            return original(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", local_only(original_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", local_only(original_connect_ex))
