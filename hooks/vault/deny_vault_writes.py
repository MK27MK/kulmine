#!/usr/bin/env python3
"""Keep the agent out of the user's branch of the Obsidian vault: the user writes every note there, because writing it is
how they learn, and the agent writes in its own branch, in the AI copy beside the vault.

`PreToolUse` on `Edit|Write|NotebookEdit|Bash`: denies an edit of a file inside the connected vault, and a shell
command that writes, copies or moves a file there (as `hooks/shell.py` reads it). The reason sends the agent to its
own branch, and to a page for a note the user would learn by writing. Silent with no vault connected.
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

DENY = ("{name} is in the user's branch of the Obsidian vault, which only the user writes. Write in your own branch "
        "instead: `kulmine vault ai path` brings in the user's latest notes and prints the AI copy's folder, where you "
        "index, lint, refactor and add notes freely, one commit per change. A note the user would learn by writing "
        "goes in the `kulmine-terms` block of a page (`kulmine:domain-expansion`), where the user edits and saves it.")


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
