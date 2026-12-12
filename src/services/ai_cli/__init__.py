"""Ask Claude or GPT through the desktop apps' command-line tools.

Claude runs through Claude Code (the ``claude.exe`` that the Claude desktop app
keeps under ``%LOCALAPPDATA%/Claude-Data``) and GPT through the Codex CLI. Both
use the subscriptions signed in on this machine; no API key is involved.

Every call is a fresh session that is not saved, in an empty temporary folder,
with every tool turned off: a model can only read the text and images it is
given and write an answer. Text from members only ever reaches a model on
standard input, never on a command line.

Anything that stops an answer (the tool is missing or signed out, the quota is
used up, a timeout, an empty reply) raises :class:`AiCliError`; the caller
decides what that means. After a failure that model is skipped for a short
while, so a used-up quota is not asked again and again.

What each model did today (calls, failures, tokens, whether it is resting) is
written to ``data/ai_usage.json`` by :class:`UsageLog`, for the control panel.

Both tools run with homes of their own under ``data/ai`` (``CODEX_HOME`` and
``CLAUDE_CONFIG_DIR``), never the owner's: the owner's global instructions
(``AGENTS.md``, ``CLAUDE.md``), skills and settings must not reach members'
chats or the review policy. The bot's Codex therefore has its own sign-in
(``codex login`` with that ``CODEX_HOME``); Claude signs in with
``CLAUDE_CODE_OAUTH_TOKEN``.
"""

import asyncio
import base64
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
from typing import Any, Optional, Sequence

from src.services.ai_cli.base import AiCliError
from src.services.ai_cli.base import Answer
from src.services.ai_cli.base import CLAUDE
from src.services.ai_cli.base import CODEX_DISABLED
from src.services.ai_cli.base import DOWN_SECONDS
from src.services.ai_cli.base import GPT
from src.services.ai_cli.base import HOME
from src.services.ai_cli.base import MAX_DRAWING_BYTES
from src.services.ai_cli.base import MAX_DRAWINGS
from src.services.ai_cli.base import MAX_RUNNING
from src.services.ai_cli.base import PROVIDERS
from src.services.ai_cli.base import QUEUE_SECONDS
from src.services.ai_cli.base import Runner
from src.services.ai_cli.base import USAGE_FILE
from src.services.ai_cli.process import _events
from src.services.ai_cli.process import _tokens
from src.services.ai_cli.process import child_environment
from src.services.ai_cli.process import find_claude
from src.services.ai_cli.process import find_codex
from src.services.ai_cli.process import isolated_environment
from src.services.ai_cli.process import run_process
from src.services.ai_cli.usage import UsageLog


class AiCli:
    """Both models, with a shared limit on how many run at once."""

    def __init__(
        self,
        *,
        claude: Optional[str] = None,
        codex: Optional[str] = None,
        runner: Runner = run_process,
        usage: Optional[UsageLog] = None,
        home: Optional[Path] = None,
    ) -> None:
        self.usage = usage
        self.home = home or HOME
        self._paths = {CLAUDE: claude, GPT: codex}
        self._looked = {CLAUDE: claude is not None, GPT: codex is not None}
        self._run = runner
        self._slots = asyncio.Semaphore(MAX_RUNNING)
        self._down_until = {CLAUDE: 0.0, GPT: 0.0}

    def path(self, provider: str) -> Optional[str]:
        if not self._looked[provider]:
            self._looked[provider] = True
            self._paths[provider] = (
                find_claude() if provider == CLAUDE else find_codex()
            )
        return self._paths[provider]

    def available(self, provider: str) -> bool:
        """True when the tool is installed (it may still be signed out or out of quota)."""
        return self.path(provider) is not None

    def report_installed(self) -> None:
        """Tell the panel which tools are present, before anyone has asked anything."""
        if self.usage is not None:
            self.usage.installed({p: self.available(p) for p in PROVIDERS})

    async def ask(
        self,
        provider: str,
        *,
        system: str,
        prompt: str,
        model: str,
        images: Sequence[str] = (),
        seconds: float = 90,
    ) -> str:
        """One answer from ``provider``, as text. ``images`` are base64 JPEGs."""
        answer = await self.ask_full(
            provider,
            system=system,
            prompt=prompt,
            model=model,
            images=images,
            seconds=seconds,
        )
        return answer.text

    async def ask_full(
        self,
        provider: str,
        *,
        system: str,
        prompt: str,
        model: str,
        images: Sequence[str] = (),
        seconds: float = 90,
        web: bool = False,
        draw: bool = False,
    ) -> Answer:
        """One answer with the model that gave it, its web searches and drawings.

        ``web`` lets the model search the web (Claude's server-side search; Codex's
        web search, which needs Codex's code mode while its shell stays off).
        ``draw`` lets GPT generate images; Claude cannot draw.
        """
        if provider not in PROVIDERS:
            raise ValueError("unknown provider")
        if draw and provider != GPT:
            raise ValueError("only GPT draws")
        if time.monotonic() < self._down_until[provider]:
            raise AiCliError("模型暫停使用中")
        executable = self.path(provider)
        if executable is None:
            raise AiCliError("找不到模型程式")
        try:
            await asyncio.wait_for(self._slots.acquire(), QUEUE_SECONDS)
        except asyncio.TimeoutError as error:
            raise AiCliError("等待模型逾時") from error
        try:
            # A request that queued while the model failed must not start it again.
            if time.monotonic() < self._down_until[provider]:
                raise AiCliError("模型暫停使用中")
            spent = [0]  # tokens, filled in even when the answer is unusable
            try:
                with tempfile.TemporaryDirectory(
                    prefix="bot-ai-", ignore_cleanup_errors=True
                ) as folder:
                    if provider == CLAUDE:
                        answer = await self._claude(
                            executable,
                            folder,
                            system,
                            prompt,
                            model,
                            images,
                            seconds,
                            spent,
                            web,
                        )
                    else:
                        answer = await self._codex(
                            executable,
                            folder,
                            system,
                            prompt,
                            model,
                            images,
                            seconds,
                            spent,
                            web,
                            draw,
                        )
            except AiCliError:
                self._down_until[provider] = time.monotonic() + DOWN_SECONDS
                if self.usage is not None:
                    self.usage.record(provider, model, spent[0], ok=False)
                raise
            if self.usage is not None:
                self.usage.record(provider, answer.model, spent[0], ok=True)
            return answer
        finally:
            self._slots.release()

    async def _call(self, provider, args, stdin, cwd, seconds):
        """Run one tool; the real runner gets only that tool's credentials."""
        if self._run is run_process:
            return await run_process(args, stdin, cwd, seconds, provider=provider)
        return await self._run(args, stdin, cwd, seconds)

    async def _claude(
        self, executable, folder, system, prompt, model, images, seconds, spent, web
    ):
        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/jpeg", "data": data},
            }
            for data in images
        ]
        content.append({"type": "text", "text": prompt})
        message = {"type": "user", "message": {"role": "user", "content": content}}
        # WebSearch runs on Anthropic's side; WebFetch (which would fetch from this
        # machine, local network included) is never offered.
        tools = (
            ["--tools", "WebSearch", "--allowedTools", "WebSearch"]
            if web
            else ["--tools", ""]
        )
        args = [
            executable,
            "-p",
            "--model",
            model,
            *tools,
            "--safe-mode",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--permission-prompts",
            "none",
            "--system-prompt",
            system,
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        _, output = await self._call(
            CLAUDE, args, (json.dumps(message) + "\n").encode("utf-8"), folder, seconds
        )
        result, used, searches = None, model, 0
        for event in _events(output):
            kind = event.get("type")
            if kind == "system" and isinstance(event.get("model"), str):
                used = event["model"]  # the model Claude Code really ran
            elif kind == "assistant":
                blocks = (event.get("message") or {}).get("content") or []
                searches += sum(
                    1
                    for block in blocks
                    if isinstance(block, dict)
                    # Claude Code reports its WebSearch tool as a tool_use;
                    # the API's own search would be a server_tool_use.
                    and (block.get("type"), block.get("name"))
                    in (("tool_use", "WebSearch"), ("server_tool_use", "web_search"))
                )
            elif kind == "result":
                result = event
                spent[0] = _tokens(event.get("usage"))
        # A used-up quota or an expired sign-in comes back as an error result.
        if (
            result is None
            or result.get("is_error")
            or not isinstance(result.get("result"), str)
            or not result["result"].strip()
        ):
            raise AiCliError("Claude 沒有回覆")
        return Answer(result["result"].strip(), used, searches)

    async def _codex(
        self,
        executable,
        folder,
        system,
        prompt,
        model,
        images,
        seconds,
        spent,
        web,
        draw,
    ):
        answer = Path(folder) / "answer.txt"
        attached: list[str] = []
        for index, data in enumerate(images):
            path = Path(folder) / f"image-{index}.jpg"
            path.write_bytes(base64.b64decode(data))
            attached += ["-i", str(path)]
        # Drawing saves a file, so it needs a writable workspace (the empty
        # temporary folder); without a shell the model cannot write anything else.
        args = [
            executable,
            "exec",
            *attached,
            "--ephemeral",
            "--skip-git-repo-check",
            "--ignore-user-config",
            "--ignore-rules",
            "-s",
            "workspace-write" if draw else "read-only",
            "-m",
            model,
            "-c",
            'model_reasoning_effort="low"',
        ]
        if web:
            args += ["-c", "tools.web_search=true"]
        if draw:
            args += ["--enable", "image_generation"]
        for feature in CODEX_DISABLED:
            # Web search and drawing only exist through Codex's code mode (checked
            # with Codex 0.162: both fail without it). Code mode runs JavaScript in an
            # isolate with no require, Deno, process or fetch: it can only call the
            # tools left on here, never read files, the environment or the network.
            # The shell and program execution stay off, and CODEX_HOME holds only the
            # bot's own sign-in.
            if feature == "code_mode_host" and (web or draw):
                continue
            if feature == "image_generation" and draw:
                continue
            args += ["--disable", feature]
        args += ["-C", folder, "-o", str(answer), "--color", "never", "--json", "-"]
        # Codex has no separate system prompt in exec mode: the instructions lead.
        stdin = f"<instructions>\n{system}\n</instructions>\n\n{prompt}"
        code, output = await self._call(
            GPT, args, stdin.encode("utf-8"), folder, seconds
        )
        thread, searches = "", 0
        for event in _events(output):
            if event.get("type") == "thread.started":
                thread = str(event.get("thread_id") or "")
            elif event.get("type") == "turn.completed":
                spent[0] += _tokens(event.get("usage"))
            elif event.get("type") == "item.completed":
                item = event.get("item") or {}
                if item.get("type") == "web_search" and item.get("query"):
                    searches += 1
        drawn = self._drawings(thread) if draw else []
        text = answer.read_text(encoding="utf-8").strip() if answer.is_file() else ""
        if code != 0 or not (text or drawn):
            raise AiCliError("GPT 沒有回覆")
        return Answer(text, model, searches, drawn)

    def _drawings(self, thread: str) -> list[bytes]:
        """Images Codex saved for this session, read and then removed."""
        if not re.fullmatch(r"[0-9a-f-]{8,64}", thread):
            return []
        folder = self.home / "codex" / "generated_images" / thread
        if not folder.is_dir():
            return []
        found = []
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                data = path.read_bytes()
                if 0 < len(data) <= MAX_DRAWING_BYTES:
                    found.append(data)
        shutil.rmtree(folder, ignore_errors=True)
        return found[:MAX_DRAWINGS]


_shared: Optional[AiCli] = None


def shared() -> AiCli:
    """The one :class:`AiCli` the bot uses, so the limit covers every caller."""
    global _shared
    if _shared is None:
        _shared = AiCli(usage=UsageLog())
    return _shared


__all__ = [
    "GPT",
    "CLAUDE",
    "AiCli",
    "AiCliError",
    "Answer",
    "CODEX_DISABLED",
    "DOWN_SECONDS",
    "HOME",
    "MAX_DRAWINGS",
    "MAX_DRAWING_BYTES",
    "MAX_RUNNING",
    "PROVIDERS",
    "QUEUE_SECONDS",
    "Runner",
    "USAGE_FILE",
    "UsageLog",
    "child_environment",
    "find_claude",
    "find_codex",
    "isolated_environment",
    "run_process",
    "shared",
]
