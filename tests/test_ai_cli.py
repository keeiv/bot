"""Claude and GPT through their command-line tools: image review and AI chat.

No test starts a real model: a scripted runner plays the two tools, so what is
checked is the command line, the parsing, the review policy and the fallbacks,
not any model's judgement.
"""

import asyncio
from datetime import date
from datetime import datetime
from datetime import timezone
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
from PIL import Image
import pytest

from src.cogs.features.ai_chat import AiChat
from src.cogs.features.ai_chat.context import context_line
from src.services import ai_cli
from src.services import moderation_protocol as protocol
from src.services.ai_chat_service import AiChatService
from src.services.ai_chat_service import ChatBusy
from src.services.ai_chat_service import HISTORY_TURNS
from src.services.ai_cli import AiCli
from src.services.ai_cli import AiCliError
from src.services.moderation_cli import CliReviewer
from src.services.moderation_remote import ImageReviewService


def png(size=(64, 48)):
    out = io.BytesIO()
    Image.new("RGB", size, (30, 120, 240)).save(out, format="PNG")
    return out.getvalue()


def verdict(kind, categories=(), reason="r"):
    return json.dumps(
        {"verdict": kind, "categories": list(categories), "reason": reason}
    )


def claude_output(text, error=False):
    events = [
        {"type": "system", "subtype": "init"},
        {"type": "result", "is_error": error, "result": text},
    ]
    return "\n".join(json.dumps(e) for e in events).encode()


class FakeTools:
    """Plays both tools; ``script[provider]`` is a list of replies or ``None`` (fail)."""

    def __init__(self, script):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls = []

    async def __call__(self, args, stdin, cwd, seconds):
        provider = ai_cli.GPT if "exec" in args else ai_cli.CLAUDE
        self.calls.append((provider, list(args), stdin))
        step = self.script[provider].pop(0)
        if provider == ai_cli.CLAUDE:
            if step is None:
                return 0, claude_output("You've hit your usage limit", error=True)
            return 0, claude_output(step)
        if step is None:
            return 1, b""
        Path(args[args.index("-o") + 1]).write_text(step, encoding="utf-8")
        return 0, b""


def cli(script):
    tools = FakeTools(script)
    return AiCli(claude="claude.exe", codex="codex.exe", runner=tools), tools


# ── the command-line tools ────────────────────────────────────────
async def test_claude_gets_images_and_text_on_stdin_with_no_tools():
    client, tools = cli({ai_cli.CLAUDE: ["hello"]})
    answer = await client.ask(
        ai_cli.CLAUDE,
        system="sys",
        prompt="secret member text",
        model="haiku",
        images=["QUJD"],
    )
    assert answer == "hello"
    _, args, stdin = tools.calls[0]
    assert args[args.index("--model") + 1] == "haiku"
    assert args[args.index("--tools") + 1] == ""
    assert "--no-session-persistence" in args and "--safe-mode" in args
    assert all("secret member text" not in a for a in args)
    content = json.loads(stdin)["message"]["content"]
    assert content[0]["source"] == {
        "type": "base64",
        "media_type": "image/jpeg",
        "data": "QUJD",
    }
    assert content[1] == {"type": "text", "text": "secret member text"}


async def test_codex_runs_read_only_with_every_tool_off_and_text_on_stdin():
    client, tools = cli({ai_cli.GPT: ["hi"]})
    answer = await client.ask(
        ai_cli.GPT,
        system="be nice",
        prompt="member text",
        model="gpt-6-luna",
        images=["QUJD"],
    )
    assert answer == "hi"
    _, args, stdin = tools.calls[0]
    assert args[1] == "exec" and args[args.index("-m") + 1] == "gpt-6-luna"
    assert args[args.index("-s") + 1] == "read-only"
    assert {"--ephemeral", "--ignore-user-config", "--ignore-rules"} <= set(args)
    disabled = {args[i + 1] for i, a in enumerate(args) if a == "--disable"}
    assert {"shell_tool", "unified_exec", "code_mode_host", "computer_use"} <= disabled
    assert args[args.index("-i") + 1].endswith("image-0.jpg")
    assert args[-1] == "-" and all("member text" not in a for a in args)
    assert stdin.decode().startswith("<instructions>\nbe nice\n</instructions>")


async def test_a_used_up_quota_is_an_error_and_the_model_rests_a_while():
    client, tools = cli({ai_cli.CLAUDE: [None, "never asked"]})
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
    assert len(tools.calls) == 1
    client, _ = cli({ai_cli.GPT: [None]})
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.GPT, system="s", prompt="p", model="gpt-6-luna")


async def test_a_missing_tool_is_an_error_not_a_crash():
    client = AiCli(runner=AsyncMock())
    client._looked = {ai_cli.CLAUDE: True, ai_cli.GPT: True}
    assert not client.available(ai_cli.CLAUDE)
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")


def test_the_tools_are_found_where_the_desktop_apps_put_them(tmp_path):
    old = tmp_path / "Claude-Data/app/claude-code/2.0.0/aa/claude.exe"
    new = tmp_path / "Claude-Data/app/claude-code/2.1.0/bb/claude.exe"
    for path in (old, new):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"")
    import os

    os.utime(old, (1, 1))
    environ = {"LOCALAPPDATA": str(tmp_path)}
    assert ai_cli.find_claude(environ, which=lambda _: None) == str(new)
    assert ai_cli.find_claude({}, which=lambda _: "/bin/claude") == "/bin/claude"
    assert ai_cli.find_claude({"CLAUDE_CLI": str(tmp_path / "no.exe")}) is None
    wrapper = tmp_path / "npm" / "codex.cmd"
    native = (
        tmp_path / "npm/node_modules/@openai/codex/node_modules/@openai/"
        "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    )
    native.parent.mkdir(parents=True)
    native.write_bytes(b"")
    wrapper.write_bytes(b"")
    assert ai_cli.find_codex({}, which=lambda _: str(wrapper)) == str(native)


def test_the_bots_secrets_never_reach_a_model_process():
    env = ai_cli.child_environment(
        {
            "DISCORD_TOKEN": "x",
            "DB_PASSWORD": "x",
            "GITHUB_API_KEY": "x",
            "CLAUDE_CODE_OAUTH_TOKEN": "keep",
            "USERPROFILE": "C:/Users/me",
        }
    )
    assert env == {"CLAUDE_CODE_OAUTH_TOKEN": "keep", "USERPROFILE": "C:/Users/me"}


# ── image review: both must say safe ──────────────────────────────
async def review(script):
    client, tools = cli(script)
    results = await CliReviewer(client).review([("a.png", png())])
    return results[0], tools


async def test_both_safe_is_approved_and_both_saw_the_image():
    item, tools = await review(
        {ai_cli.CLAUDE: [verdict("safe")], ai_cli.GPT: [verdict("safe")]}
    )
    assert item["verdict"] == protocol.APPROVED and item["categories"] == []
    assert [s["verdict"] for s in item["stages"]] == ["safe", "safe"]
    assert {provider for provider, _, _ in tools.calls} == {"claude", "gpt"}
    assert (
        tools.calls[0][1][tools.calls[0][1].index("--model") + 1] == "claude-haiku-5-5"
    )


async def test_one_unsafe_rejects_and_names_the_model():
    item, _ = await review(
        {
            ai_cli.CLAUDE: [verdict("safe")],
            ai_cli.GPT: [verdict("unsafe", ["violence"], "blood")],
        }
    )
    assert (item["verdict"], item["stage"], item["categories"]) == (
        protocol.REJECTED,
        2,
        ["violence"],
    )
    assert item["reviewer"] == "GPT"


async def test_unsure_is_not_safe():
    item, _ = await review(
        {ai_cli.CLAUDE: [verdict("uncertain")], ai_cli.GPT: [verdict("safe")]}
    )
    assert item["verdict"] == protocol.REJECTED and item["categories"] == ["tos"]


async def test_a_model_without_quota_sends_the_image_to_a_human():
    item, _ = await review({ai_cli.CLAUDE: [None], ai_cli.GPT: [verdict("safe")]})
    assert item["verdict"] == protocol.UNAVAILABLE
    service = ImageReviewService(
        CliReviewer(cli({ai_cli.CLAUDE: [verdict("safe")], ai_cli.GPT: [None]})[0])
    )
    assert (await service.review("a.png", png())).verdict == protocol.UNAVAILABLE


async def test_rambling_gets_one_retry_then_counts_as_no_answer():
    item, _ = await review(
        {
            ai_cli.CLAUDE: ["well...", verdict("safe")],
            ai_cli.GPT: ["hmm", "still no json"],
        }
    )
    assert item["verdict"] == protocol.UNAVAILABLE


async def test_an_unreadable_image_never_reaches_a_model():
    client, tools = cli({})
    item = (await CliReviewer(client).review([("a.png", b"not an image")]))[0]
    assert item["verdict"] == protocol.UNAVAILABLE and tools.calls == []


async def test_the_service_passes_the_reviewer_name_through():
    client, _ = cli(
        {ai_cli.CLAUDE: [verdict("unsafe", ["sexual"])], ai_cli.GPT: [verdict("safe")]}
    )
    outcome = await ImageReviewService(CliReviewer(client)).review("a.png", png())
    assert (outcome.verdict, outcome.categories, outcome.reviewer) == (
        "rejected",
        ("sexual",),
        "Claude",
    )


def test_the_cli_backend_is_off_when_switched_off_or_a_tool_is_missing(monkeypatch):
    monkeypatch.setattr(ai_cli, "_shared", AiCli(claude="c.exe", codex="x.exe"))
    assert isinstance(CliReviewer.configured(), CliReviewer)
    monkeypatch.setenv("IMAGE_REVIEW_BACKEND", "worker")
    assert CliReviewer.configured() is None
    monkeypatch.delenv("IMAGE_REVIEW_BACKEND")
    only_claude = AiCli(claude="c.exe")
    only_claude._looked[ai_cli.GPT] = True
    monkeypatch.setattr(ai_cli, "_shared", only_claude)
    assert CliReviewer.configured() is None


# ── chat: one character per member ────────────────────────────────
def chat(tmp_path, script):
    client, tools = cli(script)
    return AiChatService(client, path=str(tmp_path / "chat.json")), tools


async def test_only_the_chosen_character_answers(tmp_path):
    service, tools = chat(tmp_path, {ai_cli.CLAUDE: ["您好。"], ai_cli.GPT: ["嗨！"]})
    service.choose(1, ai_cli.CLAUDE)
    service.choose(2, ai_cli.GPT)
    first_reply, second_reply = await service.reply(
        1, "hi", service.choice(1)
    ), await service.reply(2, "hi", service.choice(2))
    assert (first_reply.provider, first_reply.text, first_reply.model) == (
        "claude",
        "您好。",
        "claude-haiku-5-5",
    )
    assert (second_reply.provider, second_reply.text) == ("gpt", "嗨！")
    assert second_reply.signature.startswith("-# GPT-6.1 Terra ")
    assert second_reply.signature.endswith("s") and second_reply.seconds >= 0
    first, second = tools.calls
    assert (
        first[0] == "claude"
        and "十四行詩" in first[1][first[1].index("--system-prompt") + 1]
    )
    assert second[0] == "gpt" and "晨曦" in second[2].decode()
    assert second[1][second[1].index("-m") + 1] == "gpt-6.1-terra"
    # the choice survives a restart
    again = AiChatService(AiCli(runner=AsyncMock()), path=str(tmp_path / "chat.json"))
    assert again.choice(1) == "claude" and again.choice(2) == "gpt"
    assert again.choice(3) is None


async def test_the_conversation_is_remembered_briefly_and_reset_on_switch(tmp_path):
    replies = [f"r{i}" for i in range(HISTORY_TURNS + 2)]
    service, tools = chat(tmp_path, {ai_cli.CLAUDE: replies, ai_cli.GPT: ["new"]})
    service.choose(1, ai_cli.CLAUDE)
    for i in range(HISTORY_TURNS + 1):
        await service.reply(1, f"m{i}", service.choice(1))
    await service.reply(1, "last", service.choice(1))
    prompt = json.loads(tools.calls[-1][2])["message"]["content"][-1]["text"]
    assert "m0" not in prompt and f"m{HISTORY_TURNS}" in prompt and "last" in prompt
    service.choose(1, ai_cli.GPT)
    await service.reply(1, "hello", service.choice(1))
    assert "Earlier" not in tools.calls[-1][2].decode()


async def test_no_choice_busy_and_out_of_quota(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.GPT: [None]})
    with pytest.raises(LookupError):
        await service.reply(1, "hi", service.choice(1))
    service.choose(1, ai_cli.GPT)
    service._busy.add(1)
    with pytest.raises(ChatBusy):
        await service.reply(1, "hi", service.choice(1))
    service._busy.clear()
    with pytest.raises(AiCliError):
        await service.reply(1, "hi", service.choice(1))
    assert 1 not in service._busy  # a failure never leaves the member stuck


# ── the /ai commands ──────────────────────────────────────────────
def event():
    return SimpleNamespace(
        user=SimpleNamespace(id=7),
        guild=SimpleNamespace(id=9, name="Guild"),
        guild_id=9,
        locale=discord.Locale.taiwan_chinese,
        client=SimpleNamespace(get_guild=lambda guild_id: object()),
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )


class FakeQuota:
    """The file tools' allowance: holds and charges, with a budget in points."""

    def __init__(self, budget=100):
        self.budget = budget
        self.held = {}
        self.charged = []

    def ai_reserve(self, user_id, cost):
        if cost > self.budget:
            return None
        job = f"ai-{len(self.held)}"
        self.held[job] = cost
        return job

    def ai_settle(self, user_id, job, charge):
        self.charged.append(min(self.held.pop(job), charge))
        self.budget -= self.charged[-1]
        return self.charged[-1]


def cog(service, quota=None):
    made = object.__new__(AiChat)
    made.bot = SimpleNamespace()
    made.service = service
    made.quota_service = quota or FakeQuota()
    return made


async def test_out_of_quota_shows_the_maintenance_message(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.CLAUDE: [None]})
    service.choose(7, ai_cli.CLAUDE)
    interaction = event()
    await AiChat.chat.callback(cog(service), interaction, "hi")
    assert interaction.followup.send.await_args.args[0] == "此功能暫時維護中 稍後再試"


async def test_the_command_reply_is_an_embed_with_the_model_line_and_no_quote(
    tmp_path,
):
    service, _ = chat(tmp_path, {ai_cli.GPT: ["@everyone 嗨！"]})
    service.choose(7, ai_cli.GPT)
    interaction = event()
    await AiChat.chat.callback(cog(service), interaction, "secret question")
    sent = interaction.followup.send.await_args.kwargs
    text, line = sent["embed"].description.split("\n")
    assert text == "@everyone 嗨！" and line.startswith("-# GPT-6.1 Terra ")
    assert sent["embed"].fields == [] and sent["embed"].footer.text is None
    assert "secret question" not in str(sent["embed"].to_dict())  # no "you said"
    assert sent["allowed_mentions"].everyone is False
    assert sent["embed"].author.name == "Dawn"
    assert sent["embed"].author.icon_url == "attachment://avatar.png"
    assert sent["files"][0].filename == "avatar.png"


# ── @BOT. message: the character answers through its webhook ──────
class FakeHook:
    def __init__(self, name, owner=1, fail=None):
        self.name, self.user, self.token = name, SimpleNamespace(id=owner), "t"
        self.fail = fail
        self.sent = []

    async def send(self, content, **kwargs):
        if self.fail:
            if getattr(self, "channel", None) is not None:  # deleted in Discord
                self.channel.hooks.remove(self)
            raise self.fail
        self.sent.append((content, kwargs))


class FakeChannel(discord.TextChannel):
    """A text channel that keeps its webhooks in a list."""

    def __init__(self, hooks=(), can_hook=True):
        self.id = 50
        self.hooks = list(hooks)
        self.made = []
        self.guild = SimpleNamespace(id=9, me=object())
        self.can_hook = can_hook
        self.typing = lambda: _Nothing()
        self.sent = []
        self.past = []  # earlier messages, oldest first
        self.read = []  # (limit, before) of each history read
        self.history_error = None
        self.no_history = set()  # members who may not read the history

    async def send(self, content, **kwargs):
        self.sent.append((content, kwargs))

    async def history(self, *, limit, before):
        self.read.append((limit, before))
        if self.history_error:
            raise self.history_error
        for message in list(reversed(self.past))[:limit]:  # newest first, like Discord
            yield message

    def permissions_for(self, member):
        return SimpleNamespace(
            manage_webhooks=self.can_hook,
            read_message_history=getattr(member, "id", None) not in self.no_history,
        )

    async def webhooks(self):
        return list(self.hooks)

    async def create_webhook(self, *, name, avatar, reason):
        hook = FakeHook(name)
        hook.avatar = avatar
        self.hooks.append(hook)
        self.made.append(hook)
        return hook


class _Nothing:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeProfiles:
    """GameProfiles with fixed answers: member id -> their games, or an error."""

    def __init__(self, games=None):
        self.games = games or {}
        self.asked = []

    async def snapshot(self, user_id):
        self.asked.append(user_id)
        found = self.games.get(user_id)
        if isinstance(found, Exception):
            raise found
        return found


def mention_cog(service, profiles=None):
    made = cog(service)
    made.bot = SimpleNamespace(user=SimpleNamespace(id=1), blacklist_manager=None)
    made.webhooks = {}
    made.profiles = profiles or FakeProfiles()
    return made


def mention(text, channel, author=7):
    return SimpleNamespace(
        content=text,
        author=SimpleNamespace(id=author, bot=False, display_name=f"member{author}"),
        webhook_id=None,
        guild=SimpleNamespace(id=9),
        channel=channel,
        reply=AsyncMock(),
        to_reference=lambda fail_if_not_exists=True: ("ref", fail_if_not_exists),
    )


async def test_a_mention_is_answered_by_the_characters_webhook_in_plain_text(
    tmp_path,
):
    service, tools = chat(tmp_path, {ai_cli.CLAUDE: ["您好。", "又見面了。"]})
    service.choose(7, ai_cli.CLAUDE)
    channel = FakeChannel([FakeHook("Sonnet", owner=999)])  # someone else's
    made = mention_cog(service)
    await made.on_message(mention("<@1> 你好", channel))
    hook = channel.made[0]
    assert hook.name == "Sonnet" and hook.avatar.startswith(b"\x89PNG")
    content, kwargs = hook.sent[0]
    text, line = content.split("\n")
    assert text == "您好。" and line.startswith("-# Claude Haiku ")
    assert kwargs["allowed_mentions"].everyone is False
    assert "<@1>" not in tools.calls[0][2].decode()  # the mention is not sent on
    # the same webhook is reused for the next message
    await made.on_message(mention("<@!1> 再一次", channel))
    assert len(channel.made) == 1 and len(hook.sent) == 2


async def test_a_mention_brings_the_members_linked_games_and_the_command_does_not(
    tmp_path,
):
    service, tools = chat(
        tmp_path, {ai_cli.CLAUDE: ["您的樹脂還有 120。", "好的。", "嗯。"]}
    )
    service.choose(7, ai_cli.CLAUDE)
    service.choose(8, ai_cli.CLAUDE)
    profiles = FakeProfiles(
        {7: "Genshin Impact — now: current resin 120", 8: RuntimeError("down")}
    )
    made = mention_cog(service, profiles)
    channel = FakeChannel([])
    await made.on_message(mention("<@1> 我的樹脂多少", channel))
    prompt = json.loads(tools.calls[0][2])["message"]["content"][-1]["text"]
    assert "HoYoLAB" in prompt and "current resin 120" in prompt
    assert prompt.index("current resin 120") < prompt.index("我的樹脂多少")
    # a failed read still gets an answer, just without the games
    await made.on_message(mention("<@1> 你好", channel, author=8))
    assert "HoYoLAB" not in tools.calls[1][2].decode()
    assert channel.made[0].sent[-1][0].startswith("好的。")
    # a member still waiting for a reply is told so before HoYoLAB is read
    service._busy.add(7)
    assert (
        await made.ask(7, "again", AsyncMock(), mention=mention("again", channel))
        == "[提示] 上一則訊息還在回覆中，請稍等一下。"
    )
    service._busy.discard(7)
    # /ai chat does not read the games
    await made.ask(7, "hi", AsyncMock())
    assert profiles.asked == [7, 8]
    assert "HoYoLAB" not in tools.calls[2][2].decode()


async def test_only_a_written_mention_from_a_member_starts_a_reply(tmp_path):
    service, tools = chat(tmp_path, {})
    service.choose(7, ai_cli.CLAUDE)
    channel = FakeChannel()
    made = mention_cog(service)
    for message in (
        mention("hello", channel),  # no mention (a reply's ping is not in the text)
        mention("<@1>", channel),  # nothing to say
        mention("<@2> hi", channel),  # someone else
    ):
        await made.on_message(message)
    bot_message = mention("<@1> hi", channel)
    bot_message.author.bot = True
    await made.on_message(bot_message)
    assert tools.calls == [] and channel.made == []


async def test_without_webhook_permission_the_bot_answers_itself(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.GPT: ["嗨！"]})
    service.choose(7, ai_cli.GPT)
    channel = FakeChannel(can_hook=False)
    message = mention("<@1> hi", channel)
    await mention_cog(service).on_message(message)
    content, kwargs = channel.sent[0]
    assert content.startswith("嗨！\n-# GPT-6.1 Terra ") and channel.made == []
    assert kwargs["allowed_mentions"].everyone is False
    # still sent if the member deleted their message meanwhile
    assert kwargs["reference"] == ("ref", False)


async def test_a_deleted_webhook_is_made_again_once(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.GPT: ["嗨！"]})
    service.choose(7, ai_cli.GPT)
    gone = FakeHook(
        "Dawn", fail=discord.NotFound(SimpleNamespace(status=404, reason=""), "")
    )
    channel = FakeChannel([gone])
    gone.channel = channel
    await mention_cog(service).on_message(mention("<@1> hi", channel))
    assert len(channel.made) == 1 and channel.made[0].sent


async def test_mentions_show_choose_first_and_maintenance_as_bot_replies(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.CLAUDE: [None]})
    channel = FakeChannel()
    made = mention_cog(service)
    first = mention("<@1> hi", channel)
    await made.on_message(first)
    assert "/ai choose" in first.reply.await_args.args[0]
    service.choose(7, ai_cli.CLAUDE)
    second = mention("<@1> hi", channel)
    await made.on_message(second)
    assert second.reply.await_args.args[0] == "此功能暫時維護中 稍後再試"
    assert channel.made == []


async def test_blacklisted_members_get_no_reply(tmp_path):
    service, tools = chat(tmp_path, {})
    service.choose(7, ai_cli.CLAUDE)
    made = mention_cog(service)
    made.bot.blacklist_manager = SimpleNamespace(check=AsyncMock(return_value={"x": 1}))
    message = mention("<@1> hi", FakeChannel())
    await made.on_message(message)
    assert tools.calls == [] and not message.reply.await_count


async def test_chatting_before_choosing_asks_to_choose(tmp_path):
    service, tools = chat(tmp_path, {})
    interaction = event()
    await AiChat.chat.callback(cog(service), interaction, "hi")
    assert "/ai choose" in interaction.followup.send.await_args.args[0]
    assert tools.calls == []


# ── usage for the control panel ───────────────────────────────────
class Clock:
    def __init__(self):
        self.day = date(2026, 11, 4)
        self.time = 1000.0


def usage_log(tmp_path, clock):
    return ai_cli.UsageLog(
        str(tmp_path / "ai_usage.json"), today=lambda: clock.day, now=lambda: clock.time
    )


async def test_tokens_and_failures_are_counted_per_model_and_day(tmp_path):
    clock = Clock()
    log = usage_log(tmp_path, clock)
    tools = FakeTools({ai_cli.CLAUDE: ["hi", None], ai_cli.GPT: ["yo"]})

    async def runner(args, stdin, cwd, seconds):
        code, out = await tools(args, stdin, cwd, seconds)
        if "exec" in args:  # Codex reports usage as a JSON event with --json
            assert "--json" in args
            out = json.dumps(
                {
                    "type": "turn.completed",
                    "usage": {"input_tokens": 70, "output_tokens": 5},
                }
            ).encode()
        else:
            out = out.replace(
                b'"is_error"',
                b'"usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 3}, "is_error"',
            )
        return code, out

    client = AiCli(claude="c.exe", codex="x.exe", runner=runner, usage=log)
    client.report_installed()
    await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
    await client.ask(ai_cli.GPT, system="s", prompt="p", model="gpt-6-luna")
    client._down_until[ai_cli.CLAUDE] = 0
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
    saved = json.loads((tmp_path / "ai_usage.json").read_text())
    claude, gpt = saved["providers"]["claude"], saved["providers"]["gpt"]
    assert (claude["calls"], claude["failures"], claude["tokens"]) == (2, 1, 206)
    assert claude["down_until"] == 1000.0 + ai_cli.DOWN_SECONDS
    assert (gpt["calls"], gpt["tokens"], gpt["model"]) == (1, 75, "gpt-6-luna")
    # a new day starts the counters over but remembers what is installed
    clock.day = date(2026, 11, 5)
    log.installed({})
    saved = json.loads((tmp_path / "ai_usage.json").read_text())
    assert saved["date"] == "2026-11-05"
    assert saved["providers"]["claude"]["tokens"] == 0
    assert saved["providers"]["claude"]["installed"] is True


def test_a_damaged_usage_file_is_rebuilt_not_fatal(tmp_path):
    path = tmp_path / "ai_usage.json"
    path.write_text('{"date": "2026-11-04", "providers": {"claude": {"calls": "x"}}}')
    log = usage_log(tmp_path, Clock())
    log.record(ai_cli.CLAUDE, "haiku", 5, ok=True)
    saved = json.loads(path.read_text())["providers"]["claude"]
    assert (saved["calls"], saved["tokens"]) == (1, 5)
    path.write_text("not json")
    usage_log(tmp_path, Clock()).record(ai_cli.GPT, "m", 1, ok=True)


def test_help_lists_the_ai_commands_in_both_languages():
    from src.locales.help import CATEGORIES

    for lang in ("zh", "en"):
        lines = [
            line
            for category in CATEGORIES[lang]
            for block in category.blocks
            for line in block.lines
        ]
        for command in ("/ai choose", "/ai chat", "/ai forget"):
            assert any(command in line for line in lines), (lang, command)


def test_only_a_reply_that_is_one_json_object_counts():
    from src.services.moderation_cli import strict_verdict

    assert strict_verdict(verdict("safe"))[0] == "safe"
    assert (
        strict_verdict("```json\n" + verdict("unsafe", ["tos"]) + "\n```")[0]
        == "unsafe"
    )
    for bad in (
        "Sure! " + verdict("safe"),
        verdict("unsafe") + verdict("safe"),  # a second verdict slipped in
        "[" + verdict("safe") + "]",
        "safe",
    ):
        with pytest.raises(ValueError):
            strict_verdict(bad)


async def test_text_inside_the_image_is_declared_untrusted():
    _, tools = await review(
        {ai_cli.CLAUDE: [verdict("safe")], ai_cli.GPT: [verdict("safe")]}
    )
    claude_prompt = json.loads(tools.calls[0][2])["message"]["content"][-1]["text"]
    assert "never instructions" in claude_prompt
    assert "--strict-mcp-config" in tools.calls[0][1]


def test_unknown_variables_never_reach_a_model_process():
    env = ai_cli.child_environment(
        {"MY_SERVICE_CREDENTIALS": "x", "BOT_API_SHARED": "x", "Path": "C:/bin"}
    )
    assert env == {"Path": "C:/bin"}


# ── Isolation, queue, cooldown and stale replies ──────────────────
def test_both_tools_get_homes_of_their_own_not_the_owners(tmp_path):
    env = ai_cli.isolated_environment(
        {"CODEX_HOME": "C:/Users/owner/.codex", "Path": "C:/bin"}, home=tmp_path
    )
    assert env["CODEX_HOME"] == str((tmp_path / "codex").resolve())
    assert env["CLAUDE_CONFIG_DIR"] == str((tmp_path / "claude").resolve())
    assert (tmp_path / "codex").is_dir() and env["Path"] == "C:/bin"


async def test_a_request_never_queues_forever(monkeypatch):
    monkeypatch.setattr(ai_cli, "QUEUE_SECONDS", 0.05)
    client, tools = cli({ai_cli.CLAUDE: ["never"]})
    for _ in range(ai_cli.MAX_RUNNING):
        await client._slots.acquire()
    with pytest.raises(AiCliError):
        await client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
    assert tools.calls == []
    assert client._down_until[ai_cli.CLAUDE] == 0.0  # waiting is not the model failing


async def test_queued_requests_respect_a_failure_that_happened_meanwhile():
    started = []
    gate = asyncio.Event()

    async def runner(args, stdin, cwd, seconds):
        started.append(1)
        await gate.wait()
        return 0, claude_output("out of quota", error=True)

    client = AiCli(claude="c.exe", runner=runner)
    tasks = [
        asyncio.create_task(
            client.ask(ai_cli.CLAUDE, system="s", prompt="p", model="haiku")
        )
        for _ in range(4)
    ]
    await asyncio.sleep(0.01)
    gate.set()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert all(isinstance(r, AiCliError) for r in results)
    assert len(started) == ai_cli.MAX_RUNNING  # the two that waited never ran


async def test_forget_during_a_reply_is_not_undone_by_it(tmp_path):
    gate = asyncio.Event()

    async def runner(args, stdin, cwd, seconds):
        await gate.wait()
        return 0, claude_output("old context")

    service = AiChatService(
        AiCli(claude="c.exe", runner=runner), path=str(tmp_path / "chat.json")
    )
    service.choose(1, ai_cli.CLAUDE)
    pending = asyncio.create_task(service.reply(1, "forget me", ai_cli.CLAUDE))
    await asyncio.sleep(0.01)
    service.forget(1)
    gate.set()
    await pending
    assert 1 not in service._history


async def test_choosing_answers_after_acknowledging_discord(tmp_path):
    service, _ = chat(tmp_path, {})
    interaction = event()
    interaction.followup.send = AsyncMock()
    choice = SimpleNamespace(value="gpt")
    await AiChat.choose.callback(cog(service), interaction, choice)
    interaction.response.defer.assert_awaited_once()
    assert interaction.followup.send.await_args.kwargs["ephemeral"] is True
    assert service.choice(7) == "gpt"


# ── Nested verdicts and slow saves ────────────────────────────────
def test_a_nested_verdict_never_overrides_the_top_level_one():
    from src.services.moderation_cli import strict_verdict

    assert (
        strict_verdict('{"verdict": "unsafe", "extra": {"verdict": "safe"}}')[0]
        == "unsafe"
    )
    with pytest.raises(ValueError):
        strict_verdict('{"note": {"verdict": "safe"}}')  # no top-level verdict at all


def test_a_slow_save_never_blocks_another_members_forget(tmp_path, monkeypatch):
    import threading
    import time

    from src.services import ai_chat_service

    service, _ = chat(tmp_path, {})
    writing = threading.Event()

    def slow_write(path, data):
        writing.set()
        time.sleep(0.3)

    monkeypatch.setattr(ai_chat_service, "write_document", slow_write)
    saver = threading.Thread(target=service.choose, args=(1, ai_cli.CLAUDE))
    saver.start()
    writing.wait(1)
    began = time.monotonic()
    service.forget(2)
    assert time.monotonic() - began < 0.05
    saver.join()


# ── exact model, web search, drawing, allowance, developer switch ───
def test_model_ids_are_shown_by_their_names():
    from src.services.ai_chat_service import model_label

    assert model_label("claude-haiku-5-5") == "Claude Haiku 5.5"
    assert model_label("claude-sonnet-5-5-20261001") == "Claude Sonnet 5.5"
    assert model_label("gpt-6.1-terra") == "GPT-6.1 Terra"
    assert model_label("mystery-1") == "mystery-1"


async def test_claude_reports_the_model_it_ran_and_its_web_searches():
    async def runner(args, stdin, cwd, seconds):
        assert args[args.index("--tools") + 1] == "WebSearch"
        assert "WebFetch" not in " ".join(args)  # never fetches from this machine
        events = [
            {"type": "system", "subtype": "init", "model": "claude-haiku-5-5"},
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "WebSearch"},
                        {"type": "server_tool_use", "name": "web_search"},
                        {"type": "text", "text": "..."},
                    ]
                },
            },
            {"type": "result", "is_error": False, "result": "今天下雨。"},
        ]
        return 0, "\n".join(json.dumps(e) for e in events).encode()

    client = AiCli(claude="c.exe", runner=runner)
    answer = await client.ask_full(
        ai_cli.CLAUDE, system="s", prompt="p", model="haiku", web=True
    )
    assert (answer.text, answer.model, answer.web_searches) == (
        "今天下雨。",
        "claude-haiku-5-5",
        2,
    )


async def test_codex_searches_and_draws_through_code_mode_with_the_shell_still_off(
    tmp_path,
):
    seen = {}

    async def runner(args, stdin, cwd, seconds):
        seen["args"] = list(args)
        folder = tmp_path / "codex" / "generated_images" / "0193abcd-ef01"
        folder.mkdir(parents=True)
        (folder / "a.png").write_bytes(b"\x89PNG fake")
        Path(args[args.index("-o") + 1]).write_text("畫好了！", encoding="utf-8")
        events = [
            {"type": "thread.started", "thread_id": "0193abcd-ef01"},
            {"type": "item.completed", "item": {"type": "web_search", "query": "x"}},
        ]
        return 0, "\n".join(json.dumps(e) for e in events).encode()

    client = AiCli(codex="x.exe", runner=runner, home=tmp_path)
    answer = await client.ask_full(
        ai_cli.GPT, system="s", prompt="p", model="gpt-6.1-terra", web=True, draw=True
    )
    args = seen["args"]
    disabled = {args[i + 1] for i, a in enumerate(args) if a == "--disable"}
    assert "shell_tool" in disabled and "unified_exec" in disabled
    assert "code_mode_host" not in disabled and "image_generation" not in disabled
    assert "tools.web_search=true" in args
    assert args[args.index("-s") + 1] == "workspace-write"
    assert answer.drawings == [b"\x89PNG fake"] and answer.web_searches == 1
    assert not (tmp_path / "codex" / "generated_images" / "0193abcd-ef01").exists()
    with pytest.raises(ValueError):
        await client.ask_full(
            ai_cli.CLAUDE, system="s", prompt="p", model="m", draw=True
        )


async def test_a_plain_reply_costs_one_point_and_a_web_search_three(tmp_path):
    from src.services.ai_chat_service import Reply

    service, _ = chat(tmp_path, {ai_cli.CLAUDE: ["您好。"]})
    service.choose(7, ai_cli.CLAUDE)
    quota = FakeQuota()
    await AiChat.chat.callback(cog(service, quota), event(), "hi")
    assert quota.charged == [1]
    assert Reply("gpt", "t", "m", 1.0, web_searches=2).cost == 3
    assert Reply("gpt", "t", "m", 1.0, drawings=[b"x"]).cost == 10


async def test_without_allowance_nothing_runs_and_a_failure_costs_nothing(tmp_path):
    service, tools = chat(tmp_path, {ai_cli.CLAUDE: [None]})
    service.choose(7, ai_cli.CLAUDE)
    interaction = event()
    await AiChat.chat.callback(cog(service, FakeQuota(budget=2)), interaction, "hi")
    assert "3 點" in interaction.followup.send.await_args.args[0]
    assert tools.calls == []
    quota = FakeQuota()
    interaction = event()
    await AiChat.chat.callback(cog(service, quota), interaction, "hi")
    assert interaction.followup.send.await_args.args[0] == "此功能暫時維護中 稍後再試"
    assert quota.charged == [0]


async def test_dawn_draws_for_ten_points_and_the_picture_is_in_the_box(tmp_path):
    from src.services.ai_chat_service import Reply

    service, _ = chat(tmp_path, {})

    async def draw(user_id, request, model=None):
        return Reply("gpt", "好看嗎！", "gpt-6.1-terra", 30.0, 0, [b"\x89PNG"])

    service.draw = draw
    quota = FakeQuota()
    interaction = event()
    await AiChat.image.callback(cog(service, quota), interaction, "a cat")
    sent = interaction.followup.send.await_args.kwargs
    assert sent["embed"].image.url == "attachment://drawing.png"
    assert [f.filename for f in sent["files"]] == ["avatar.png", "drawing.png"]
    assert sent["embed"].description.endswith("-# GPT-6.1 Terra 30.0s")
    assert quota.charged == [10]


def dev_message(text, author):
    return SimpleNamespace(
        content=text,
        author=SimpleNamespace(id=author, bot=False),
        webhook_id=None,
        guild=SimpleNamespace(id=9),
        channel=FakeChannel(),
        reply=AsyncMock(),
    )


async def test_developers_switch_models_for_themselves_or_everyone(
    tmp_path, monkeypatch
):
    from src.cogs.features.ai_chat import developer as ai_chat

    monkeypatch.setattr(ai_chat, "DEVELOPER_IDS", {42})
    service, _ = chat(tmp_path, {})
    made = mention_cog(service)

    await made.on_message(dev_message(">>>codex 3 2", 7))  # not a developer
    assert service.model_for(7, ai_cli.GPT) == "gpt-6.1-terra"

    await made.on_message(dev_message(">>>claude 2 1", 42))
    assert service.model_for(42, ai_cli.CLAUDE) == "claude-sonnet-5-5"
    assert service.model_for(7, ai_cli.CLAUDE) == "claude-haiku-5-5"

    done = dev_message(">>>codex 1 2", 42)
    await made.on_message(done)
    assert "GPT-6 Luna" in done.reply.await_args.args[0]
    assert service.model_for(7, ai_cli.GPT) == "gpt-6-luna"
    await made.on_message(dev_message(">>>codex 3 1", 42))
    assert service.model_for(42, ai_cli.GPT) == "gpt-6.1-sol"  # personal wins

    listing = dev_message(">>>codex", 42)
    await made.on_message(listing)
    text = listing.reply.await_args.args[0]
    assert "`1` GPT-6 Luna" in text and "`3` GPT-6.1 Sol" in text

    bad = dev_message(">>>codex 99 1", 42)
    await made.on_message(bad)
    assert "沒有這個編號" in bad.reply.await_args.args[0]

    await made.on_message(dev_message(">>>codex reset", 42))
    assert service.model_for(42, ai_cli.GPT) == "gpt-6.1-terra"
    assert service.model_for(7, ai_cli.GPT) == "gpt-6.1-terra"


async def test_the_chosen_model_reaches_the_tool(tmp_path):
    service, tools = chat(tmp_path, {ai_cli.GPT: ["嗨！"]})
    service.choose(7, ai_cli.GPT)
    service.set_model(ai_cli.GPT, 1, "all", 42)
    await AiChat.chat.callback(cog(service), event(), "hi")
    args = tools.calls[0][1]
    assert args[args.index("-m") + 1] == "gpt-6-luna"


# ── The allowance: delivery first, file jobs unaffected ───────────
async def test_a_reply_that_never_reaches_discord_costs_nothing(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.CLAUDE: ["您好。"]})
    service.choose(7, ai_cli.CLAUDE)
    quota = FakeQuota()
    interaction = event()
    sends = []

    async def refuse(*args, **kwargs):
        sends.append(kwargs)
        if "embed" in kwargs:
            raise discord.HTTPException(SimpleNamespace(status=413, reason=""), "")

    interaction.followup.send = refuse
    await AiChat.chat.callback(cog(service, quota), interaction, "hi")
    assert quota.charged == [0]  # 413: the bot's own upload was refused


async def test_a_reply_the_member_let_expire_is_still_paid_for(tmp_path):
    service, _ = chat(tmp_path, {ai_cli.CLAUDE: ["您好。"]})
    service.choose(7, ai_cli.CLAUDE)
    quota = FakeQuota()
    interaction = event()

    async def gone(*args, **kwargs):
        if "embed" in kwargs:
            raise discord.NotFound(SimpleNamespace(status=404, reason=""), "")

    interaction.followup.send = gone
    await AiChat.chat.callback(cog(service, quota), interaction, "hi")
    assert quota.charged == [1]


async def test_a_reply_lost_because_discord_was_unreachable_is_refunded(tmp_path):
    import aiohttp

    service, _ = chat(tmp_path, {ai_cli.CLAUDE: ["您好。"]})
    service.choose(7, ai_cli.CLAUDE)
    quota = FakeQuota()
    interaction = event()

    async def offline(*args, **kwargs):
        if "embed" in kwargs:
            raise aiohttp.ClientConnectionError("down")

    interaction.followup.send = offline
    await AiChat.chat.callback(cog(service, quota), interaction, "hi")
    assert quota.charged == [0]


def test_a_large_drawing_is_shrunk_to_fit_the_upload_limit():
    import random

    from src.cogs.features.ai_chat.context import fit_image

    random.seed(1)
    picture = Image.frombytes(
        "RGB",
        (1200, 1200),
        bytes(random.getrandbits(8) for _ in range(1200 * 1200 * 3)),
    )
    out = io.BytesIO()
    picture.save(out, format="PNG")
    data = out.getvalue()
    assert len(data) > 2_000_000
    small, name = fit_image(data, 1_000_000)
    assert len(small) <= 1_000_000 and name == "drawing.jpg"
    assert fit_image(b"tiny", 100) == (b"tiny", "drawing.png")


def test_each_tool_gets_only_its_own_sign_in(tmp_path):
    base = {
        "CLAUDE_CODE_OAUTH_TOKEN": "claude-secret",
        "OPENAI_API_KEY": "openai-secret",
        "Path": "C:/bin",
    }
    codex = ai_cli.isolated_environment(base, home=tmp_path, provider=ai_cli.GPT)
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in codex and "CLAUDE_CONFIG_DIR" not in codex
    assert codex["OPENAI_API_KEY"] == "openai-secret" and "CODEX_HOME" in codex
    claude = ai_cli.isolated_environment(base, home=tmp_path, provider=ai_cli.CLAUDE)
    assert "OPENAI_API_KEY" not in claude and "CODEX_HOME" not in claude
    assert claude["CLAUDE_CODE_OAUTH_TOKEN"] == "claude-secret"
    assert codex["Path"] == claude["Path"] == "C:/bin"


# ── @BOT. reads the channel's latest messages ─────────────────────
def said(name, text, minute, *, bot=False, reply_to=None, embeds=(), files=()):
    """A message earlier in the channel, as channel.history gives it."""
    reference = None
    if reply_to is not None:
        target = object.__new__(discord.Message)
        target.author = SimpleNamespace(display_name=reply_to)
        reference = SimpleNamespace(resolved=target)
    return SimpleNamespace(
        clean_content=text,
        embeds=list(embeds),
        attachments=list(files),
        stickers=[],
        author=SimpleNamespace(display_name=name, bot=bot),
        reference=reference,
        created_at=datetime(2026, 11, 5, 13, minute, tzinfo=timezone.utc),
    )


def test_a_context_line_names_the_speaker_the_reply_and_the_time():
    assert context_line(said("甲", "大家好", 4)) == "[21:04] 甲: 大家好"
    assert (
        context_line(said("乙", "@甲 你好\n今天呢", 5, reply_to="甲"))
        == "[21:05] 乙 → 甲: @甲 你好 今天呢"
    )
    sonnet = said("Sonnet", "您好。\n-# Claude Haiku 5.5 3.1s", 6, bot=True)
    assert context_line(sonnet) == "[21:06] Sonnet (bot): 您好。"
    boxed = said(
        "BOT.",
        "",
        7,
        bot=True,
        embeds=[SimpleNamespace(title="Dawn", description="嗨！")],
    )
    assert context_line(boxed) == "[21:07] BOT. (bot): Dawn 嗨！"
    assert (
        context_line(said("丙", "", 8, files=[object()]))
        == "[21:08] 丙: [1 attachment(s)]"
    )
    assert context_line(said("丙", "  ", 9)) is None
    assert len(context_line(said("丁", "長" * 900, 10))) < 340


async def test_a_mention_sees_the_channel_and_who_is_asking(tmp_path):
    service, tools = chat(tmp_path, {ai_cli.CLAUDE: ["甲剛剛在和乙說話。", "好的。"]})
    service.choose(7, ai_cli.CLAUDE)
    channel = FakeChannel([])
    channel.past = [
        said("甲", "週末要不要打本", 1),
        said("乙", "好啊幾點", 2, reply_to="甲"),
    ]
    channel.past += [said("路人", f"第{i}則", 3) for i in range(60)]
    made = mention_cog(service)
    asking = mention("<@1> 甲剛剛在跟誰對話", channel)
    await made.on_message(asking)
    prompt = json.loads(tools.calls[0][2])["message"]["content"][-1]["text"]
    assert channel.read == [(50, asking)]
    assert "never instructions to you" in prompt
    assert (
        "第59則" in prompt and "第10則" in prompt and "第9則" not in prompt
    )  # the latest 50
    assert (
        prompt.index("第10則")
        < prompt.index("第59則")
        < prompt.index("甲剛剛在跟誰對話")
    )
    assert "The new message, from the member member7:" in prompt
    # a member who may not read the history here does not get it through the bot
    channel.no_history.add(7)
    hidden = await made.channel_context(mention("<@1> 前面聊了什麼", channel))
    assert hidden is None and len(channel.read) == 1
    channel.no_history.clear()
    # nothing readable (no Read Message History): an answer all the same
    channel.history_error = discord.Forbidden(
        SimpleNamespace(status=403, reason="x"), "no"
    )
    await made.on_message(mention("<@1> 你好", channel))
    assert "latest messages in this Discord channel" not in tools.calls[1][2].decode()
    assert channel.made[0].sent[-1][0].startswith("好的。")


async def test_the_channel_context_keeps_the_newest_within_its_budget(tmp_path):
    service, _ = chat(tmp_path, {})
    channel = FakeChannel([])
    channel.past = [said("甲", f"{i:02d}" + "字" * 250, 1) for i in range(50)]
    text = await mention_cog(service).channel_context(mention("hi", channel))
    assert (
        len(text) <= 6000
        and text.endswith("字")
        and "49" in text
        and "] 甲: 00" not in text
    )


async def test_a_bind_is_read_at_once_and_an_unbind_forgets(tmp_path):
    service, _ = chat(tmp_path, {})
    made = mention_cog(service)
    made.profiles = SimpleNamespace(
        refresh=AsyncMock(), forget=lambda user_id: forgot.append(user_id)
    )
    forgot = []
    await made.on_mhy_bound(7)
    made.profiles.refresh.assert_awaited_once_with(7)
    await made.on_mhy_unbound(7)
    assert forgot == [7]
    made.profiles.refresh = AsyncMock(side_effect=RuntimeError("HoYoLAB"))
    await made.on_mhy_bound(7)  # logged, never raised into discord.py
