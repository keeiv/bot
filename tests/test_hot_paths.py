"""What every message costs: the checks that run for each one stay cheap."""

from types import SimpleNamespace
from unittest.mock import Mock

import discord

from src.cogs.core.message_logger import MessageLogger
from src.cogs.features.age_guard import AgeGuard
from src.services import message_log_service
from src.services.age_guard_service import AgeGuardService
from src.services.anti_spam import AntiSpamManager
from src.services.blacklist_manager import BlacklistManager
from src.services.message_log_service import MessageLogService


def message_in(guild_id, message_id, content="hello"):
    return SimpleNamespace(
        author=Mock(spec=discord.Member, id=7, bot=False, roles=[]),
        guild=SimpleNamespace(id=guild_id),
        id=message_id,
        content=content,
        channel=SimpleNamespace(id=3),
        attachments=[],
    )


# ── Message log ───────────────────────────────────────────────────
async def test_a_new_message_takes_one_storage_job(monkeypatch):
    jobs = []

    async def counted(function, *args):
        jobs.append(function.__name__)
        return function(*args)

    monkeypatch.setattr("src.cogs.core.message_logger.run_storage", counted)
    logger = object.__new__(MessageLogger)
    logger.service = MessageLogService()
    logger.service.set_log_channel_id(1, 99)
    await MessageLogger.on_message(logger, message_in(1, 10))
    await MessageLogger.on_message(logger, message_in(2, 20))
    assert jobs == ["keep_message", "keep_message"]
    assert logger.service.get_record(1, 10)["original_content"] == "hello"
    assert logger.service.get_record(2, 20) is None


def test_a_message_delivered_twice_keeps_its_first_copy():
    service = MessageLogService()
    service.set_log_channel_id(1, 99)
    assert service.keep_message(1, 10, "first", 7, 3) is True
    assert service.keep_message(1, 10, "second", 7, 3) is True
    assert service.get_record(1, 10)["original_content"] == "first"
    assert service.keep_message(2, 20, "elsewhere", 7, 3) is False


def test_no_log_channels_anywhere_is_remembered_too(monkeypatch):
    reads = []

    def read(path):
        reads.append(path)
        return {}

    monkeypatch.setattr(message_log_service, "read_document", read)
    service = MessageLogService()
    for message_id in range(5):
        assert service.keep_message(1, message_id, "x", 7, 3) is False
    assert len(reads) == 1
    service.invalidate_log_channels()
    service.get_log_channel_id(1)
    assert len(reads) == 2


def test_log_channels_are_still_handed_out_as_copies():
    service = MessageLogService()
    service.set_log_channel_id(1, 99)
    service.load_log_channels()["1"] = 5
    assert service.get_log_channel_id(1) == 99


# ── Age guard ─────────────────────────────────────────────────────
async def test_a_message_without_an_age_never_asks_for_settings(monkeypatch):
    jobs = []

    async def counted(function, *args):
        jobs.append(function.__name__)
        return function(*args)

    monkeypatch.setattr("src.cogs.features.age_guard.run_storage", counted)
    cog = AgeGuard.__new__(AgeGuard)
    cog.service = AgeGuardService()
    await AgeGuard.on_message(cog, message_in(1, 10, "good morning"))
    assert jobs == []
    await AgeGuard.on_message(cog, message_in(1, 11, "我今年14歲"))
    assert jobs == ["get_config"]


# ── Anti-spam ─────────────────────────────────────────────────────
def test_checking_messages_reads_settings_without_changing_them():
    manager = AntiSpamManager()
    manager.update_settings(1, {"enabled": True, "similar_enabled": True})
    manager.update_whitelist(1, "add", role_id=77, channel_id=15)
    before = manager.get_settings(1)
    member = SimpleNamespace(roles=[SimpleNamespace(id=5)])
    for number in range(30):
        manager.is_invite_link("discord.gg/abcdef", 1)
        manager.check_message(1, 7, "hello there friend", 10 + number % 3, member)
    assert manager.get_settings(1) == before
    assert manager._view(1) == before
    assert manager.is_whitelisted(1, member, 15) is True

    # The public snapshot stays detached from what the checks read.
    manager.get_settings(1)["whitelisted_channels"].append(10)
    assert manager.is_whitelisted(1, member, 10) is False


def test_a_server_without_saved_settings_reads_the_defaults():
    manager = AntiSpamManager()
    assert manager._view(404) == manager.get_settings(404)
    assert manager.check_message(404, 7, "hello", 10) == []


# ── Blacklist ─────────────────────────────────────────────────────
def test_a_blacklist_answer_is_the_callers_own_copy():
    manager = BlacklistManager()
    manager.local_add(7, "raid", mode="global_ban")
    first = manager.local_check(7)
    first["source"] = "local"
    first["reason"] = "changed by the caller"
    again = manager.local_check(7)
    assert again["reason"] == "raid"
    assert "source" not in again
    assert manager.local_check(8) is None
