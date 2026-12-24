#!/usr/bin/env python3
"""Show the agent the rules for instructing agents before it writes a harness file.

`PreToolUse` on `Edit|Write|NotebookEdit`: the first edit of a harness file in a session is denied once, with the rules of
`rules.md` beside this script as the reason, so the agent writes the file knowing them and retries. The model check of
`hooks/judge/judge_text.py` then reads every edit of a harness file against the same rules.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness_files import is_harness_file  # noqa: E402

RULES = Path(__file__).resolve().parent / "rules.md"
STATE = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "harness-guide"
DENY = ("kulmine: {name} instructs an agent. Write it against these rules, then retry the edit. This reminder comes "
        "once a session.\n\n{rules}")


def marker(session: str) -> Path:
    return STATE / re.sub(r"[^\w-]", "_", session)


def denial(event: dict) -> dict | None:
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


def main() -> None:
    answer = denial(json.load(sys.stdin))
    if answer:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()
