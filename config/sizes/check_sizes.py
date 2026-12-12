"""Keeps the project's Python files a size a person can hold in their head.

Run by CI on every pull request.

- A Python file under src/ or services/ may run to LIMIT lines.
- The files that were already longer when this check came in are listed in
  config/sizes/oversized.json with the length they had. Each may shrink, never
  grow. Split one below LIMIT and it leaves the list.
- Nothing new joins the list: a new file over LIMIT, or a listed one grown past
  its mark, is split instead.

    python config/sizes/check_sizes.py            check
    python config/sizes/check_sizes.py --update   lower the marks to what the
                                                   files are now, and drop the
                                                   files now within LIMIT or
                                                   gone (it never raises a mark
                                                   or adds a file)
"""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "config" / "sizes" / "oversized.json"
FOLDERS = ("src", "services")
LIMIT = 600


def lengths() -> dict[str, int]:
    """Every Python file in FOLDERS, by its path from the root, with its line count."""
    out = {}
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*.py")):
            with path.open(encoding="utf-8") as handle:
                out[path.relative_to(ROOT).as_posix()] = sum(1 for _ in handle)
    return out


def load() -> dict[str, int]:
    """The listed files and their marks."""
    return json.loads(LIST.read_text(encoding="utf-8")) if LIST.exists() else {}


def problems(files: dict[str, int], listed: dict[str, int]) -> list[str]:
    """What stands between the repository and a passing check."""
    found = []
    for path, lines in files.items():
        mark = listed.get(path)
        if mark is None and lines > LIMIT:
            found.append(
                f"{path}: {lines} lines. The limit is {LIMIT}, and this file is "
                "new to being long. Split it into modules that each do one thing."
            )
        elif mark is not None and lines > mark:
            found.append(
                f"{path}: {lines} lines, grown past its mark of {mark} in "
                "config/sizes/oversized.json. Listed files may shrink, never "
                "grow: move what was added (or something older) into a module "
                "of its own."
            )
    for path, mark in listed.items():
        if path not in files:
            found.append(
                f"{path}: listed in config/sizes/oversized.json but gone. "
                "Run python config/sizes/check_sizes.py --update."
            )
        elif files[path] <= LIMIT:
            found.append(
                f"{path}: {files[path]} lines, within the limit now, yet still "
                f"listed at {mark}. Run python config/sizes/check_sizes.py --update."
            )
        elif files[path] < mark:
            found.append(
                f"{path}: {files[path]} lines, shorter than its mark of {mark}. "
                "Run python config/sizes/check_sizes.py --update so the mark "
                "follows it down."
            )
    return found


def update(files: dict[str, int], listed: dict[str, int]) -> dict[str, int]:
    """The list with every mark lowered to its file, and nothing added."""
    return {
        path: min(mark, files[path])
        for path, mark in sorted(listed.items())
        if path in files and files[path] > LIMIT
    }


def main() -> int:
    """Check, or with --update rewrite the list; the exit code says which failed."""
    files = lengths()
    listed = load()
    if "--update" in sys.argv[1:]:
        LIST.write_text(
            json.dumps(update(files, listed), indent=2) + "\n", encoding="utf-8"
        )
        listed = load()
    found = problems(files, listed)
    for line in found:
        print(line)
    if found:
        print(f"\n{len(found)} size problem(s).")
        return 1
    print(f"Sizes hold: {len(files)} files, {len(listed)} still over {LIMIT} lines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
