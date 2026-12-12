"""Providers, limits, the answer type and the error of the AI command-line tools."""

from dataclasses import dataclass
from dataclasses import field
import os
from pathlib import Path
from typing import Awaitable, Callable, Sequence

CLAUDE, GPT = "claude", "gpt"
PROVIDERS = (CLAUDE, GPT)
MAX_RUNNING = 2  # model processes at the same time, for chat and review together
DOWN_SECONDS = 60  # after a failure, that model is not asked for this long
QUEUE_SECONDS = 45  # how long a request may wait for a free model process
MAX_DRAWINGS = 4  # images kept from one drawing request
MAX_DRAWING_BYTES = 20 * 1024 * 1024
USAGE_FILE = "data/ai_usage.json"
HOME = Path(os.getenv("AI_CLI_HOME", "data/ai"))

# Codex features that would let a model act on this machine or reach out of it.
CODEX_DISABLED = (
    "shell_tool",
    "unified_exec",
    "code_mode_host",
    "shell_snapshot",
    "apps",
    "plugins",
    "remote_plugin",
    "memories",
    "multi_agent",
    "image_generation",
    "view_image",
    "browser_use",
    "browser_use_external",
    "in_app_browser",
    "computer_use",
    "hooks",
    "skill_search",
    "tool_suggest",
    "sleep_tool",
    "goals",
)

# Environment the tools keep: everything except the bot's own secrets.
# The only environment a model process gets: what Windows and the two tools need
# to start, find their sign-in and reach the network. Nothing of the bot's own.
_PASS = {
    name.upper()
    for name in (
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "OS",
        "PROCESSOR_ARCHITECTURE",
        "NUMBER_OF_PROCESSORS",
        "USERNAME",
        "USERDOMAIN",
        "COMPUTERNAME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "TEMP",
        "TMP",
        "LANG",
        "LC_ALL",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "SSL_CERT_FILE",
        "NODE_EXTRA_CA_CERTS",
        # sign-in and configuration of the two tools
        "CLAUDE_CODE_OAUTH_TOKEN",
        "CLAUDE_CONFIG_DIR",
        "ANTHROPIC_API_KEY",
        "CODEX_HOME",
        "OPENAI_API_KEY",
    )
}

Runner = Callable[[Sequence[str], bytes, str, float], Awaitable[tuple[int, bytes]]]


@dataclass(frozen=True)
class Answer:
    text: str
    model: str  # the model that answered, as the tool reports it
    web_searches: int = 0
    drawings: list[bytes] = field(default_factory=list)


class AiCliError(Exception):
    """The model did not answer: missing, signed out, out of quota, or timed out."""
