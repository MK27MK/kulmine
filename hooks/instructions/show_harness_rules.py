#!/usr/bin/env python3
"""Show the agent the guide on harness files when it first edits one.

`PreToolUse` on `Edit|Write|NotebookEdit`: at the session's first edit of a harness file, the guide on harness files
(`RULES`) goes into the agent's context. The edit goes through.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import harness_files  # noqa: E402
from hook_rules import source_text, without_ids  # noqa: E402

RULES = "rules/harness-files.md"
STATE = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "harness-guide"
CONTEXT = ("kulmine: {name} instructs an agent. Write it by this guide, and check this edit against it. This reminder "
           "comes once a session.\n\n{rules}")


def marker(session: str) -> Path:
    return STATE / re.sub(r"[^\w-]", "_", session)


def is_first_edit(session: str, file_path: str) -> bool:
    """Whether this is the session's first edit of a harness file. The answer yes comes once: a marker records it."""
    if not session or marker(session).exists() or not harness_files.is_harness_file(file_path):
        return False
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        marker(session).touch()
    except OSError:
        # A guide that forgets it spoke would repeat itself at every edit: it stays silent instead.
        return False
    return True


def guide(event: dict) -> dict | None:
    """The guide for the agent's context at its first edit of a harness file; None otherwise."""
    tool_input = event.get("tool_input") or {}
    edited_path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not edited_path:
        return None
    edited_file = Path(event.get("cwd") or os.getcwd()).resolve() / edited_path
    if not is_first_edit(str(event.get("session_id") or ""), str(edited_file)):
        return None
    context = CONTEXT.format(name=edited_file.name, rules=without_ids(source_text(RULES)))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}


def main() -> None:
    hook_output = guide(json.load(sys.stdin))
    if hook_output:
        print(json.dumps(hook_output))


if __name__ == "__main__":
    main()
