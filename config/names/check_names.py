"""Keeps the names that servers, saved data and the website depend on.

Run by CI on every pull request. It loads every cog without connecting to
Discord and compares what it finds with config/names/locked.json:

- slash commands, context menus and prefix commands: names, options, option
  types, choices, default permissions, where they may be used, and how many
  checks guard each one;
- every cog by name, with the events it listens to and its background loops:
  other code finds cogs by name, and a listener or a loop that goes missing
  when a cog is taken apart fails without a sound;
- the custom ids of buttons, selects and forms, which messages already sent
  still carry;
- the routes of the dashboard API, which the website calls;
- document keys and table names, which stored data is filed under;
- the names of environment variables, which every deployment's .env uses.

A locked name may not disappear or change, and anything new must be added to
the lock. When a change is truly meant, run

    python config/names/check_names.py --update

and commit locked.json with it: the diff shows exactly what was renamed,
added or removed. Descriptions and message text are not locked, and neither
is anything in a file Git does not track: a private cog kept on one machine
is nobody else's contract.
"""

import asyncio
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess  # nosec B404  # runs git with fixed arguments
import sys
import tempfile
from typing import Any
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(__file__).with_name("locked.json")
CREDENTIALS = (
    "DISCORD_TOKEN",
    "BLACKLIST_API_KEY",
    "MORI_BLACK_TOKEN",
    "GITHUB_TOKEN",
    "API_KEY",
    "BOT_API_ENABLED",
    "BOT_API_SECRET",
)


def isolate() -> None:
    """Point the bot at empty temporary data, with no credentials and no .env."""
    sys.path.insert(0, str(ROOT))
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["GENSHIN_ENCRYPTION_KEY"] = base64.urlsafe_b64encode(b"0" * 32).decode()
    for name in CREDENTIALS:
        os.environ.pop(name, None)
    os.chdir(tempfile.mkdtemp(prefix="check-names-"))


def tracked_modules() -> set[str] | None:
    """The modules under src/ that Git tracks, or None when Git cannot say."""
    try:
        listed = subprocess.run(  # nosec B603 B607  # fixed arguments, no input
            ["git", "ls-files", "src"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    modules = {
        line[:-3].replace("/", ".")
        for line in listed.splitlines()
        if line.endswith(".py")
    }
    # A package is known by its own name, not by its __init__.
    return modules | {
        name[: -len(".__init__")] for name in modules if name.endswith(".__init__")
    }


TRACKED = tracked_modules()


def counted(module: str | None) -> bool:
    """Whether a command defined in this module is part of the lock."""
    return TRACKED is None or module is None or module in TRACKED


def home(command: Any) -> str | None:
    """The module a command was written in."""
    callback = getattr(command, "callback", None)
    return getattr(callback, "__module__", None) or getattr(command, "module", None)


def flags(value: Any) -> list[str] | None:
    """The names set on an install or context flag set."""
    if value is None:
        return None
    return sorted(
        name
        for name in dir(value)
        if not name.startswith("_") and getattr(value, name) is True
    )


def describe(command: Any) -> dict[str, Any]:
    """One application command, with its options or its subcommands."""
    from discord import app_commands

    permissions = getattr(command, "default_permissions", None)
    found: dict[str, Any] = {
        "name": command.name,
        "kind": type(command).__name__,
        "default_permissions": getattr(permissions, "value", None),
        "guild_only": getattr(command, "guild_only", None),
        "contexts": flags(getattr(command, "allowed_contexts", None)),
        "installs": flags(getattr(command, "allowed_installs", None)),
    }
    if isinstance(command, app_commands.ContextMenu):
        found["menu"] = command.type.name
    elif isinstance(command, app_commands.Group):
        found["children"] = sorted(
            (describe(child) for child in command.commands),
            key=lambda child: child["name"],
        )
    else:
        found["checks"] = len(command.checks)
        found["options"] = [
            {
                "name": option.name,
                "type": option.type.name,
                "required": option.required,
                "choices": [[choice.name, choice.value] for choice in option.choices],
                "min": option.min_value,
                "max": option.max_value,
                "channel_types": sorted(kind.name for kind in option.channel_types),
                "autocomplete": bool(option.autocomplete),
            }
            for option in command.parameters
        ]
    return found


def scan_source() -> dict[str, list[str]]:
    """The names that only appear as text in the source."""
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((ROOT / "src").rglob("*.py"))
        if counted(path.relative_to(ROOT).with_suffix("").as_posix().replace("/", "."))
    )
    return {
        "custom_ids": sorted(
            set(re.findall(r"custom_id\s*=\s*f?[\"']([^\"']+)[\"']", text))
        ),
        "data_paths": sorted(
            set(re.findall(r"[\"'](data/[A-Za-z0-9_./{}-]+)[\"']", text))
        ),
        "environment": sorted(
            set(
                re.findall(
                    r"(?:getenv|environ\.get|environ)\(?\[?\s*[\"']([A-Z][A-Z0-9_]+)[\"']",
                    text,
                )
            )
        ),
        "tables": sorted(
            set(re.findall(r"CREATE TABLE(?: IF NOT EXISTS)?\s+`?([A-Za-z_]+)", text))
        ),
    }


async def collect() -> dict[str, Any]:
    """Everything the lock holds, as the code stands now."""
    import discord
    from discord.ext import tasks
    import genshin

    # The HoYoLAB cog refreshes its character names over the network on load.
    genshin.utility.update_characters_any = AsyncMock()
    from src.bot import Bot

    found: dict[str, Any] = {}
    async with Bot() as bot:
        with contextlib.redirect_stdout(io.StringIO()):
            await bot.load_cogs()
        commands: list[dict[str, Any]] = []
        for kind in (
            discord.AppCommandType.chat_input,
            discord.AppCommandType.user,
            discord.AppCommandType.message,
        ):
            commands += [
                describe(command)
                for command in bot.tree.get_commands(type=kind)
                if counted(home(command))
            ]
        found["app_commands"] = sorted(
            commands, key=lambda command: (command["kind"], command["name"])
        )
        found["prefix_commands"] = sorted(
            (
                {
                    "name": command.qualified_name,
                    "aliases": sorted(command.aliases),
                    "options": list(command.clean_params),
                    "checks": len(command.checks),
                }
                for command in bot.walk_commands()
                if counted(home(command))
            ),
            key=lambda command: command["name"],
        )
        found["cogs"] = {
            name: {
                "listeners": sorted(
                    f"{event}: {handler.__name__}"
                    for event, handler in cog.get_listeners()
                ),
                "loops": sorted(
                    f"{attribute}: {loop.seconds}s {loop.minutes}m {loop.hours}h"
                    f" at {loop.time}"
                    for owner in type(cog).__mro__
                    for attribute, loop in vars(owner).items()
                    if isinstance(loop, tasks.Loop)
                ),
            }
            for name, cog in sorted(bot.cogs.items())
            if counted(type(cog).__module__)
        }
        found["persistent_ids"] = sorted(
            str(getattr(item, "custom_id", None))
            for view in bot.persistent_views
            if counted(type(view).__module__)
            for item in view.children
        )
        api = bot.get_cog("DashboardAPI")
        app = api.create_app("x" * 40)  # type: ignore[union-attr]
        found["routes"] = sorted(
            f"{route.method} {route.resource.canonical}"
            for route in app.router.routes()
            if route.method != "HEAD"
        )
    found.update(scan_source())
    return found


def differences(locked: Any, now: Any, where: str = "") -> list[str]:
    """Every place the two differ, by its path."""
    if isinstance(locked, dict) and isinstance(now, dict):
        found = []
        for key in sorted(set(locked) | set(now)):
            if key not in now:
                found.append(f"{where}{key}: locked, and gone from the code")
            elif key not in locked:
                found.append(f"{where}{key}: new, and not in the lock")
            else:
                found += differences(locked[key], now[key], f"{where}{key}.")
        return found
    if isinstance(locked, list) and isinstance(now, list):
        if all(isinstance(item, str) for item in locked + now):
            gone = sorted(set(locked) - set(now))
            new = sorted(set(now) - set(locked))
            return [
                f"{where[:-1]}: locked, and gone from the code: {item}" for item in gone
            ] + [f"{where[:-1]}: new, and not in the lock: {item}" for item in new]
        if all(isinstance(item, dict) and "name" in item for item in locked + now):
            return differences(
                {item["name"]: item for item in locked},
                {item["name"]: item for item in now},
                where,
            )
    if locked != now:
        return [f"{where[:-1]}: locked as {locked!r}, now {now!r}"]
    return []


def main() -> int:
    """Check, or with --update rewrite the lock; the exit code says which failed."""
    isolate()
    now = asyncio.run(collect())
    if "--update" in sys.argv[1:]:
        LOCK.write_text(
            json.dumps(now, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"Lock written: {LOCK.relative_to(ROOT).as_posix()}")
        return 0
    locked = json.loads(LOCK.read_text(encoding="utf-8"))
    found = differences(locked, now)
    for line in found:
        print(line)
    if found:
        print(
            f"\n{len(found)} name(s) differ from config/names/locked.json. Servers, "
            "saved data and the website depend on these names. If the change is "
            "meant, run python config/names/check_names.py --update and commit "
            "locked.json with it."
        )
        return 1
    print(
        f"Names hold: {len(now['app_commands'])} application commands, "
        f"{len(now['prefix_commands'])} prefix commands, {len(now['cogs'])} cogs, "
        f"{len(now['routes'])} routes, "
        f"{len(now['data_paths'])} data paths, {len(now['tables'])} tables."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
