import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord


def test_cleanup_nonempty_logs():
    from src.services.message_log_service import MessageLogService

    service = MessageLogService()
    service.set_log_channel_id(1, 99)
    service.add_record(1, 2, "old", 3, 4)
    with service.store.transaction(write=True) as db:
        db.execute("UPDATE message_log SET created_at='2000-01-01T00:00:00+08:00'")
    assert service.cleanup_old_logs() == 1


def test_unused_type_module_imports():
    importlib.import_module("src.bot_types.bot_types")


async def test_giveaway_restart_keeps_both_views():
    from src.cogs.features.giveaway import Giveaway

    bot = discord.Client(intents=discord.Intents.default())
    cog = object.__new__(Giveaway)
    cog.bot = bot
    cog.service = SimpleNamespace(
        list_all_active=lambda: [
            ("first", {"message_id": 111}),
            ("second", {"message_id": 222}),
        ]
    )
    try:
        await cog.on_ready()
        assert len(bot.persistent_views) == 2
        views = bot._connection._view_store._views
        assert views[111][(2, "giveaway_enter")].view.giveaway_id == "first"
        assert views[222][(2, "giveaway_enter")].view.giveaway_id == "second"
        await cog.on_ready()
        assert len(bot.persistent_views) == 2
    finally:
        await bot.close()


async def test_repeated_initialization_no_task_leak():
    from src.utils.database_manager import get_database_manager
    from src.utils.runtime import close_optimizations
    from src.utils.runtime import initialize_optimizations

    try:
        await initialize_optimizations()
        first = get_database_manager()
        task = first._cleanup_task
        await initialize_optimizations()
        assert first is get_database_manager()
        assert get_database_manager()._cleanup_task is task
    finally:
        await close_optimizations()
    assert task.done()
    await close_optimizations()


async def test_auto_role_verification_member_api():
    from unittest.mock import Mock

    from src.cogs.features.management import Management

    role = object()
    member = Mock(spec=discord.Member)
    member.pending = True
    member.roles = []
    member.guild = SimpleNamespace(id=1, member_count=2, get_role=lambda _: role)
    member.add_roles = AsyncMock()
    cog = object.__new__(Management)
    from src.services.management_service import ManagementService

    cog.service = ManagementService()
    cog.service.add_auto_role("1", {"require_verification": True, "role_id": 3})
    await cog.on_member_join(member)
    member.add_roles.assert_not_awaited()
    member.pending = False
    await cog.on_member_update(SimpleNamespace(pending=True), member)
    member.add_roles.assert_awaited_once_with(role, reason="自動角色分配")
