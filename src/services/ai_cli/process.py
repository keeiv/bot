"""Finding the command-line tools, the environment they run in, and running one."""

import asyncio
import json
import os
from pathlib import Path
import shutil
from typing import Any, Callable, Optional, Sequence

from src.services.ai_cli.base import _PASS
from src.services.ai_cli.base import AiCliError
from src.services.ai_cli.base import HOME


def find_claude(
    environ: Optional[dict[str, str]] = None, which: Callable[..., Any] = shutil.which
) -> Optional[str]:
    """``CLAUDE_CLI``, else the desktop app's Claude Code, else ``claude`` on PATH."""
    environ = dict(os.environ) if environ is None else environ
    if environ.get("CLAUDE_CLI"):
        return environ["CLAUDE_CLI"] if Path(environ["CLAUDE_CLI"]).is_file() else None
    base = environ.get("LOCALAPPDATA")
    if base:
        # The app updates Claude Code into a new versioned folder; take the newest.
        found = sorted(
            Path(base).glob("Claude-Data/*/claude-code/*/*/claude.exe"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if found:
            return str(found[0])
    return which("claude")


def find_codex(
    environ: Optional[dict[str, str]] = None, which: Callable[..., Any] = shutil.which
) -> Optional[str]:
    """``CODEX_CLI``, else ``codex`` on PATH (its native ``codex.exe`` when npm-installed)."""
    environ = dict(os.environ) if environ is None else environ
    if environ.get("CODEX_CLI"):
        return environ["CODEX_CLI"] if Path(environ["CODEX_CLI"]).is_file() else None
    found = which("codex")
    if not found:
        return None
    # npm installs a .cmd wrapper; the real program sits in the package folder.
    native = sorted(
        Path(found).parent.glob(
            "node_modules/@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"
        )
    )
    return str(native[0]) if native else found


def child_environment(environ: Optional[dict[str, str]] = None) -> dict[str, str]:
    """The environment for a model process: an allowlist, so no bot secret can leak."""
    environ = dict(os.environ) if environ is None else environ
    return {key: value for key, value in environ.items() if key.upper() in _PASS}


# Each tool's own sign-in; the other tool never receives it.
_CREDENTIALS = {
    "claude": {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY"},
    "gpt": {"CODEX_HOME", "OPENAI_API_KEY"},
}


def isolated_environment(
    environ: Optional[dict[str, str]] = None,
    home: Optional[Path] = None,
    provider: Optional[str] = None,
) -> dict[str, str]:
    """The allowlisted environment, pointed at the bot's own homes for both tools.

    With ``provider`` the other tool's credentials are left out as well.
    """
    home = (home or HOME).resolve()
    env = child_environment(environ)
    if provider is not None:
        foreign = set().union(
            *(keys for name, keys in _CREDENTIALS.items() if name != provider)
        )
        for key in [k for k in env if k.upper() in foreign]:
            del env[key]
    for key in [k for k in env if k.upper() in ("CODEX_HOME", "CLAUDE_CONFIG_DIR")]:
        del env[key]
    for name, key, owner in (
        ("codex", "CODEX_HOME", "gpt"),
        ("claude", "CLAUDE_CONFIG_DIR", "claude"),
    ):
        if provider in (None, owner):
            folder = home / name
            folder.mkdir(parents=True, exist_ok=True)
            env[key] = str(folder)
    return env


async def run_process(
    args: Sequence[str],
    stdin: bytes,
    cwd: str,
    seconds: float,
    provider: Optional[str] = None,
) -> tuple[int, bytes]:
    """Run ``args`` with ``stdin``; returns the exit code and standard output."""
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=cwd,
            env=isolated_environment(provider=provider),
            creationflags=0x08000000 if os.name == "nt" else 0,  # CREATE_NO_WINDOW
        )
    except OSError as error:
        raise AiCliError("無法啟動模型程式") from error
    try:
        output, _ = await asyncio.wait_for(process.communicate(stdin), seconds)
    except BaseException as error:
        if process.returncode is None:
            process.kill()
            await process.wait()
        if isinstance(error, asyncio.TimeoutError):
            raise AiCliError("模型回覆逾時") from error
        raise
    return process.returncode or 0, output


def _tokens(usage: Any) -> int:
    """Input plus output tokens from a tool's usage report (cached input included)."""
    if not isinstance(usage, dict):
        return 0
    total = 0
    for key in (
        "input_tokens",
        "output_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
    ):
        value = usage.get(key)
        if type(value) is int and value > 0:
            total += value
    return total


def _events(output: bytes):
    for line in output.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event
