#!/usr/bin/env python3
"""Keep the agent from writing the user's Obsidian vault: the user writes every note, because writing it is how they
learn.

`PreToolUse` on `Edit|Write|NotebookEdit|Bash`: denies an edit of a file inside the connected vault, and a shell
command that writes, copies or moves a file there (as `hooks/shell.py` reads it). The reason tells the agent to
propose the note on a page instead, where the user edits and saves it. Silent with no vault connected.
"""

import json
import os
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS.parent / "app"))
import shell  # noqa: E402
import vault  # noqa: E402

DENY = ("{name} is in the user's Obsidian vault, which only the user writes. Propose a new note's text in the "
        "`kulmine-terms` block of a page instead (`kulmine:domain-expansion`): the user edits it there and saves it. "
        "Fix existing notes (frontmatter, links, names) in the AI copy (your own git worktree of the vault): `kulmine "
        "vault ai start TOPIC`, with TOPIC the fix's subject, prints its folder, and the user merges your commits from the "
        "Context screen.")


def touched_paths(tool_name: str, tool_input: dict, cwd: Path) -> list[Path]:
    """The files the call writes, copies onto or moves away, resolved against `cwd`."""
    if tool_name != "Bash":
        return [cwd / Path(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))]
    command = str(tool_input.get("command") or "")
    names = shell.written_paths(command, str(cwd))
    for sources, destination in shell.copies(command):
        names += [*sources, destination]
    return [cwd / Path(name).expanduser() for name in names]


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_vault = vault.connected()
    if connected_vault is None:
        return
    vault_folder = connected_vault.resolve()
    cwd = Path(payload.get("cwd") or os.getcwd())
    for path in touched_paths(str(payload.get("tool_name") or ""), payload.get("tool_input") or {}, cwd):
        if str(path) != str(cwd) and path.resolve().is_relative_to(vault_folder):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY.format(name=path.name),
            }}, ensure_ascii=False))
            return


if __name__ == "__main__":
    main()
