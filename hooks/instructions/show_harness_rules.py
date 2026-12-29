#!/usr/bin/env python3
"""Show the agent the rules for instructing agents before it writes a harness file, and keep text out of `CLAUDE.md`.

`PreToolUse` on `Edit|Write|NotebookEdit`:

- The script denies the first edit of a harness file in a session once, with the guide on harness files (`RULES`) as
  the reason, so the agent writes the file knowing them and retries. The model check of `hooks/judge/judge_text.py` then
  reads every edit of a harness file against the same rules.
- The script denies each edit that brings text into a `CLAUDE.md`, since the text belongs in its `AGENTS.md`. An edit that
  only takes text out goes through.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import harness_files  # noqa: E402
from hook_rules import source_text, without_ids  # noqa: E402
from repository import is_scratch  # noqa: E402

RULES = "rules/harness-files.md"
STATE = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "harness-guide"
RULES_REASON = ("kulmine: {name} instructs an agent. Write it by this guide, then retry the edit. This reminder comes "
                "once a session.\n\n{rules}")
PLACE_REASON = ("kulmine: HARNESS004 A CLAUDE.md holds only the import of its AGENTS.md, so that every agent reads the same text. "
                "{move_step}Write your text in `{agents_file}`, and give `{claude_file}` the one line `{import_line}`.")
MOVE_STEP = ("First run `kulmine harness claude-md --move {claude_file}`: it moves the text already there, with the user's "
             "approvals and comments. ")
RULES_BESIDE_PLACE = "\n\nWrite it by this guide. This reminder comes once a session.\n\n{rules}"


def marker(session: str) -> Path:
    return STATE / re.sub(r"[^\w-]", "_", session)


def text_after_edit(tool_input: dict, text_before: str) -> str:
    """The text of the file after a `Write` or an `Edit`."""
    if "content" in tool_input:
        return str(tool_input["content"])
    replaced_text, new_text = str(tool_input.get("old_string") or ""), str(tool_input.get("new_string") or "")
    if not replaced_text:
        return text_before or new_text
    return text_before.replace(replaced_text, new_text, -1 if tool_input.get("replace_all") else 1)


def own_lines(claude_text: str, import_line: str) -> set[str]:
    """The lines of a `CLAUDE.md` beside its import and its comments."""
    visible_text = harness_files.COMMENT.sub("", harness_files.text_beside_import(claude_text, import_line))
    return {line.strip() for line in visible_text.splitlines()} - {""}


def place_reason(claude_file: Path, tool_input: dict, cwd: Path) -> str | None:
    """The reason to deny an edit that brings text into a `CLAUDE.md`; None for any other edit."""
    if is_scratch(str(claude_file), cwd) or not harness_files.is_shared_claude_file(claude_file):
        return None
    import_line = harness_files.import_line(claude_file)
    text_before = claude_file.read_text(encoding="utf-8", errors="replace") if claude_file.is_file() else ""
    lines_before = own_lines(text_before, import_line)
    if own_lines(text_after_edit(tool_input, text_before), import_line) <= lines_before:
        return None
    move_step = MOVE_STEP.format(claude_file=shlex.quote(str(claude_file))) if lines_before else ""
    return PLACE_REASON.format(move_step=move_step, agents_file=harness_files.shared_file(claude_file), claude_file=claude_file,
                               import_line=import_line)


def is_first_edit(session: str, file_path: str) -> bool:
    """Whether this is the session's first edit of a harness file. The answer yes comes once: a marker records it."""
    if not session or marker(session).exists() or not harness_files.is_harness_file(file_path):
        return False
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        marker(session).touch()
    except OSError:
        # A guide that forgets it spoke would deny every edit: it stays silent instead.
        return False
    return True


def denial(event: dict) -> dict | None:
    """The deny that keeps text out of a `CLAUDE.md`, hands the agent the rules, or does both at once; None otherwise."""
    tool_input = event.get("tool_input") or {}
    edited_path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not edited_path:
        return None
    cwd = Path(event.get("cwd") or os.getcwd()).resolve()
    edited_file = cwd / edited_path
    deny_reason = place_reason(edited_file, tool_input, cwd)
    if is_first_edit(str(event.get("session_id") or ""), str(edited_file)):
        rules = without_ids(source_text(RULES))
        deny_reason = (deny_reason + RULES_BESIDE_PLACE.format(rules=rules) if deny_reason
                       else RULES_REASON.format(name=edited_file.name, rules=rules))
    if deny_reason is None:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": deny_reason,
    }}


def main() -> None:
    deny_response = denial(json.load(sys.stdin))
    if deny_response:
        print(json.dumps(deny_response))


if __name__ == "__main__":
    main()
