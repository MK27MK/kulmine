#!/usr/bin/env python3
"""Recognize the harness files of a project: the files that instruct an agent.

A harness file, by its path inside its git repository: a `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or `SKILL.md`
anywhere; a `.md` file in a skill's folder other than its `README.md`; a `.md` file at any depth in `rules/`,
`agents/`, `output-styles/` or `commands/` at the root or under a `.claude/`, of the root or of a folder; a hook's
`hooks/<hook>/rules.md`. `mechanism` also names the way each one reaches the agent.

`harness_files.py [list] [--root DIR]` (`kulmine harness`) prints the harness files of the repository around DIR, one path a line, for the
review of the `instructing-agents` skill.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

MECHANISM_BY_NAME = {"CLAUDE.md": "instructions", "CLAUDE.local.md": "instructions", "AGENTS.md": "instructions", "SKILL.md": "skill"}
MECHANISM_BY_FOLDER = {"rules": "rule", "agents": "subagent", "output-styles": "output style", "commands": "command"}


def git_root(folder: Path) -> Path:
    try:
        top = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True, timeout=10).stdout.strip()
        return Path(top).resolve()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return folder.resolve()


def mechanism(relative: str) -> str | None:
    """The way the file at `relative`, a path from its repository's root, reaches the agent: "instructions", "rule", "skill",
    "subagent", "command", "output style" or "hook rules". None for a file that instructs no agent."""
    parts = Path(relative).parts
    if not parts or not parts[-1].endswith(".md"):
        return None
    if parts[-1] in MECHANISM_BY_NAME:
        return MECHANISM_BY_NAME[parts[-1]]
    folders = parts[:-1]
    if ".claude" in folders:
        folders = folders[len(folders) - folders[::-1].index(".claude"):]
    if folders[:1] == ("skills",) and len(folders) >= 2:
        return None if parts[-1] == "README.md" else "skill"
    if folders and folders[0] in MECHANISM_BY_FOLDER:
        return MECHANISM_BY_FOLDER[folders[0]]
    return "hook rules" if len(folders) == 2 and folders[0] == "hooks" and parts[-1] == "rules.md" else None


def is_harness_path(relative: str) -> bool:
    """Whether a path relative to its repository's root names a harness file."""
    return mechanism(relative) is not None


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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine harness", description="Print the repository's harness files.")
    parser.add_argument("command", nargs="?", choices=["list"], default="list")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR")
    options = parser.parse_args(argv)
    print("\n".join(harness_files(git_root(options.root))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
