<div align="center">

**EN** | [繁中](../CONTRIBUTING.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/logo/bot-logo-wordmark-en-light.png">
  <img src="../assets/logo/bot-logo-wordmark-en.png" alt="BOT." width="226">
</picture>

</div>

# Contributing

Bug fixes, features, tests and documentation updates are all welcome. Every change reaches `main` through a pull request: outside contributions from a fork, maintainers from a branch. `main` is protected, a pull request is merged only once all of CI passes, and nobody can push to it directly.

> [!NOTE]
> This is a translation of the [Chinese contributing guide](../CONTRIBUTING.md), which remains the primary version. Pages marked (Chinese) are only available in Chinese for now.

## Scope of changes

Small fixes and documentation updates can go straight to a PR. For new dependencies, changes to data formats or database tables, cross-module architecture changes, or changes to existing commands or permissions, open an issue first that explains the goal, compatibility impact and migration path, and only then start implementing.

## Using AI tools

**Writing code with the help of AI is allowed**, and no contribution is turned down for it. We have also written AI plugins for this project: [BOT.dev](https://github.com/keeiv/bot-dev) for Claude Code and [BOT.dev for Codex](https://github.com/keeiv/bot-dev-codex) for Codex. See [AI plugins](#ai-plugins) below. The conditions follow; CI checks the first two, and a pull request that fails them cannot be merged:

- **An AI is not a co-author.** The co-author lines at the end of a commit message (`Co-authored-by:`) must not name an AI tool, and a tool's signature such as "Generated with …" must not be left in. CI reads every commit in the PR: each co-author must be a person's GitHub account, named by their noreply address (`ID+login@users.noreply.github.com`). The same goes for a commit's author and committer: neither may be a bot account or an AI tool's account, even one that GitHub lists as an ordinary user. This holds for the maintainers too. If it stops you, reword those commit messages and push again.
- **Outside contributors say whether AI was used.** Tick one box under "AI 輔助" in the PR description. With neither or both ticked, CI does not pass. The maintainers do not fill it in. After editing the description, close and reopen the PR (or push another commit) to run the check again.
- **The responsibility is yours.** You answer for what you send: if something goes wrong, it falls on the person who sent it, not on the tool.

**A pull request is merged only when it has no security problems.** Whoever wrote the code, and with whatever tool, a security problem found in review or by CI keeps it from passing until it is fixed. Before you send one, make sure that:

- You have read and understood every line you send, and can explain in review why it is written that way. Do not send code you cannot follow.
- No token, password or key is hard-coded, and no secret reaches a log, an error message or a reply.
- User input never reaches a shell command, SQL, a file path or a URL unchecked.
- No existing permission check, origin check or rate limit is loosened or bypassed.
- Outside requests use HTTPS, keep certificate verification on, and have a timeout.
- A new dependency is a real, maintained package with no known high-severity advisory. Tools sometimes suggest package names that do not exist; check before installing.
- Changes that touch permissions, credentials, file uploads or outside connections come with tests, and pass the Bandit scan in CI.

Comments are for whoever maintains the code next: say why the code does what it does, and leave out conversations with a tool or the history of how it was changed.

### AI plugins

Claude Code and Codex each have a plugin, and the two carry the same content: they tell the AI the architecture, the test rules, what counts as done and how changes are shipped, matched to whether you maintain the project or contribute to it (contributors go through a fork and a pull request). Both apply these rules only inside a BOT. checkout.

| | Claude Code | Codex |
| --- | --- | --- |
| Plugin | [BOT.dev](https://github.com/keeiv/bot-dev) | [BOT.dev for Codex](https://github.com/keeiv/bot-dev-codex) |
| Load the project rules | Automatically inside the project | `$bot-dev` |
| See the project's current state | `/scan` | `$bot-scan` |
| Run the same checks as CI | `/bot-check` | `$bot-check` |

#### Installing in Claude Code

Type this in the Claude Code prompt, and answer `y` when it asks to add the marketplace:

```
/plugin install bot-dev --marketplace keeiv/bot-dev
```

#### Installing in Codex

Run these in a terminal, then start a new Codex session:

```
codex plugin marketplace add keeiv/bot-dev-codex
codex plugin add bot-dev-codex@bot-dev-codex-local
```

Both plugins guess your role from your Git settings; that is only a hint and grants no permission to push. The plugins only help: they do not replace this guide or waive the testing and security requirements, and the conditions above still apply.

## Development environment

The minimum is Python 3.11; production runs Python 3.13, and CI tests Python 3.11–3.13 on Linux. `pyproject.toml` is the source of truth for dependency and tool versions.

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Activate it on Linux / macOS:

```bash
source .venv/bin/activate
```

Install the runtime and development dependencies:

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

For the `.env` settings needed to run the bot and for the MySQL migration, see the [README](README.en.md). The regular test suite needs neither a Discord token nor a production MySQL server: tests run against temporary data with outbound network access restricted.

## Code and data access

- Use clear English names for functions, classes and variables. Comments and docstrings are in English; the text members see lives in `src/locales`, in both English and Traditional Chinese.
- Section banners have one form: `# ── Title ───`, padded with dashes to 68 characters. `tests/test_comment_style.py` checks both rules.
- Log messages describe the event, state and cause; don't write them as instructions aimed at a particular operator.
- Cogs handle Discord arguments, permissions, confirmations and presentation. Business changes go through public service methods; never modify a service's settings dict or private cache directly. Query results are independent copies. A failed save must raise, and in-memory state is only published after a successful save.
- See the [development guide](DEVELOPMENT.md) (Chinese) for how new features are loaded and layered. every module or package inside an area of `src/cogs` is loaded automatically as one extension, so pure helpers belong in `src/utils` or `src/services`; there is no manual load list to maintain.
- Business documents go through `src/utils/document_store.py`. In MySQL mode, never read or write the old JSON files directly, and never fall back to the pre-migration snapshot when the database fails.
- Synchronous database and external-service calls must not block the Discord event loop for long. Wrap a full synchronous read-modify-save in `run_storage()`; for network calls, use an async client, or run them in the background with a sensible timeout.
- Interaction commands should respond or defer before any slow work, and handle expired interactions and API timeouts.
- Keep existing encryption keys and encrypted cookies. If the original key is missing, never generate a replacement that would overwrite existing accounts.

## Data migration and test isolation

Production storage uses Oracle MySQL 8.4 with PyMySQL. Business documents are stored as complete JSON in `documents`; operational history, caches, metrics and audit data live in separate tables.

Any storage change must be checked for compatibility with existing data. Before migrating, stop every writer to the sources, back up the original JSON / SQLite files and the encryption key, then verify source hashes, document contents and table rows. A failed migration must roll back its transaction and must never delete the original files or backups.

Regular tests:

```bash
python -m pytest -q
```

MySQL integration tests always run in a dedicated MySQL 8.4 job on CI. To run them locally, set up a separate MySQL account and test database; the database name must end in `_test`. The example below uses a test database created beforehand, with connection details supplied through environment variables for the test process:

```powershell
$env:MYSQL_INTEGRATION_TEST = "1"
$env:MYSQL_TEST_DATABASE = "new_bot_test"
python -m pytest tests/test_mysql_storage.py tests/test_storage_reliability.py tests/test_service_boundaries.py tests/test_achievement_storage.py tests/test_content_alignment.py tests/test_tool_mysql.py -q
```

The test account must not have any privileges on the production database, and integration tests must never point at it. It's expected for these tests to be skipped in a regular run.

## Formatting and checks

Sort imports first, then format:

```bash
python -m isort src tests
python -m black src tests
```

Before committing, run the same checks as CI:

```bash
python config/sizes/check_sizes.py
python config/names/check_names.py
python -m pytest -q
python -m flake8 src tests
python -m black --check src tests
python -m isort --check-only src tests
python -m bandit -r src -ll
```

### File sizes

A Python file under `src` may run to 600 lines. The files that were already longer when this check came in are listed in `config/sizes/oversized.json` with the length they had: each may shrink, never grow, and leaves the list once it is within 600 lines. No new file joins the list; one that grows past the limit is split into modules that each do one thing. After shortening a listed file, run `python config/sizes/check_sizes.py --update` and commit the list with it.

### Locked names

Servers, saved data and the website know the bot by names: command and option names, every cog's name with the events it listens to and its background loops, the `custom_id` of buttons and forms, the dashboard API's routes, document keys and table names, and the names of environment variables. They are recorded in `config/names/locked.json`, and CI loads every cog and compares: a locked name may not disappear or change, and a new one must be added. When an addition or a rename is truly meant, run `python config/names/check_names.py --update` and commit `locked.json` with it; the diff shows exactly which names changed. Descriptions and message text are not locked.

### About tests

New tests should check observable behavior, error handling or data integrity; avoid hitting production services or mirroring implementation details. For text-only changes, reviewing the content, links and diff is enough; there's no need to restart the bot.

## Commits and pull requests

Commit messages and PR titles use Conventional Commits prefixes followed by a short description in Traditional Chinese:

- `feat:` new feature, e.g. `feat: 導入 MySQL 儲存與資料遷移`
- `fix:` bug fix, e.g. `fix: 修復資料庫未啟動時的機器人初始化`
- `docs:` documentation
- `style:` formatting
- `refactor:` refactoring
- `test:` tests
- `chore:` chores

A PR description follows the template's three sections: **問題** (what is wrong or missing now), **變更** (what changed and how it behaves afterwards) and **驗證** (the checks you actually ran and their results, and the ones you did not run). Outside contributors also tick a box under "AI 輔助"; the maintainers do not. If it involves a data migration, also describe backups, compatibility and how to roll back, and link any related issue. The bot and the website live in separate repositories, so submit cross-project changes to each one separately.

A PR with a security problem is not merged; see the checklist under [Using AI tools](#using-ai-tools). It applies to every contribution, not only those made with a tool.

Only commit files related to your change. Never commit `.env`, tokens, passwords, encryption keys, cookies, user data, database files or local backups; documentation and examples should use empty or placeholder values only.

## License

The current version is licensed under **AGPL-3.0-only**, authored by **Keeiv**. See [LICENSE](../LICENSE) for the full text and [NOTICE](../NOTICE) for copyright notices. New contributions are accepted under the same license, and contributor and third-party copyright notices are preserved.

If a modified version is offered as an interactive network service, it must tell users, somewhere they can see it, how to get the complete corresponding source for the running version. That source should include whatever is needed to build and install it, but no tokens, passwords, cookies or user data.

Releases already published under MIT can still be used on those terms; the old notice is kept in [LICENSES/MIT-legacy.txt](../LICENSES/MIT-legacy.txt).
