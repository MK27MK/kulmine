#!/usr/bin/env python3
"""Recognize the harness files of a project (the files that instruct an agent) and guide the agent before it writes one.

A harness file, by its path inside its git repository: a `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or `SKILL.md`
anywhere; a `.md` file in a skill's folder other than its `README.md`; a `.md` file at any depth in `rules/`,
`agents/`, `output-styles/` or `commands/` at the root or under `.claude/`; a hook's `hooks/<hook>/rules.md`.

`harness_files.py guide`, on `PreToolUse` for `Edit|Write|NotebookEdit`: the first edit of a harness file in a session is denied once, with the
rules of `rules.md` beside this script as the reason, so the agent writes the file knowing them and retries. The model
check of `hooks/judge/judge_text.py` then reads every edit of a harness file against the same rules.

`harness_files.py [list] [--root DIR]` (`kulmine harness`) prints the harness files of the repository around DIR, one path a line, for the
periodic review of the `instructing-agents` skill.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RULES = Path(__file__).resolve().parent / "rules.md"
STATE = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "harness-guide"
HARNESS_NAMES = {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "SKILL.md"}
HARNESS_FOLDERS = {"rules", "agents", "output-styles", "commands"}
DENY = ("kulmine: {name} instructs an agent. Write it against these rules, then retry the edit. This reminder comes "
        "once a session.\n\n{rules}")


def git_root(folder: Path) -> Path:
    try:
        top = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True, timeout=10).stdout.strip()
        return Path(top).resolve()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return folder.resolve()


def is_harness_path(relative: str) -> bool:
    """Whether a path relative to its repository's root names a harness file."""
    parts = Path(relative).parts
    if not parts or not parts[-1].endswith(".md"):
        return False
    if parts[-1] in HARNESS_NAMES:
        return True
    folders = parts[:-1]
    if folders[:1] == (".claude",):
        folders = folders[1:]
    if folders[:1] == ("skills",) and len(folders) >= 2:
        return parts[-1] != "README.md"
    if folders and folders[0] in HARNESS_FOLDERS:
        return True
    return len(folders) == 2 and folders[0] == "hooks" and parts[-1] == "rules.md"


def is_harness_file(file_path: str) -> bool:
    path = Path(os.path.realpath(file_path))
    root = git_root(path.parent if path.parent.is_dir() else Path.cwd())
    try:
        return is_harness_path(path.relative_to(root).as_posix())
    except ValueError:
        return False


def harness_files(root: Path) -> list[str]:
    try:
        listed = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "--", "*.md"],
                                capture_output=True, text=True, check=True, timeout=20).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    return sorted(path for path in listed.splitlines() if is_harness_path(path) and (root / path).is_file())


def marker(session: str) -> Path:
    return STATE / re.sub(r"[^\w-]", "_", session)


def guide(event: dict) -> dict | None:
    """The deny that hands the agent the rules, on the session's first edit of a harness file; None otherwise."""
    session = str(event.get("session_id") or "")
    tool_input = event.get("tool_input") or {}
    file_path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not session or not file_path or marker(session).exists():
        return None
    if not os.path.isabs(file_path):
        file_path = str(Path(event.get("cwd") or os.getcwd()) / file_path)
    if not is_harness_file(file_path):
        return None
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        marker(session).touch()
    except OSError:
        # A guide that cannot remember it spoke would deny every edit: it stays silent instead.
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": DENY.format(name=Path(file_path).name, rules=RULES.read_text(encoding="utf-8")),
    }}


def main(argv: list[str]) -> int:
    if argv[:1] == ["guide"]:
        answer = guide(json.load(sys.stdin))
        if answer:
            print(json.dumps(answer))
        return 0
    parser = argparse.ArgumentParser(prog="kulmine harness", description="Print the repository's harness files.")
    parser.add_argument("command", nargs="?", choices=["list"], default="list")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR")
    options = parser.parse_args(argv)
    print("\n".join(harness_files(git_root(options.root))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
