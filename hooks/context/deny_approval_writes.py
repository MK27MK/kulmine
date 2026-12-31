#!/usr/bin/env python3
"""Deny every write to the record of the texts a person approved: only a person approves, in kulmine's web app.

`PreToolUse` on `Edit|Write|Bash`: denies a write to `.kulmine/approvals.json` (a file tool, a Bash step that names
the file and writes, a copy onto it) and a call to the pages' approve endpoints, with the rule on approvals of
`rules/judgment.md` as the reason. The guard keeps an approval a person's, so it stays on when the user disables a group of
kulmine's pieces, and only its own switch stops it (`protects` in `app/architecture.json`).
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shell  # noqa: E402
from hook_rules import text_of  # noqa: E402

APPROVALS = ".kulmine/approvals.json"
# One step of a shell command: the text between `;`, `&&`, `||`, `|` and line breaks.
SHELL_STEP = re.compile(r";|&&|\|\|?|\n")
# A write to the approvals file: a redirect into it, or an in-place edit or file tool in a step naming the file.
SHELL_REDIRECT = re.compile(r">>?\s*['\"]?[^\s'\"]*" + re.escape(APPROVALS))
SHELL_WRITE = re.compile(r"\btee\b|\bsed\s+-i|\b(?:mv|rm|truncate|dd|sponge)\b|\bgit\s+(?:checkout|restore)\b"
                         r"|\bopen\(|write_text|\.write\(")
# The app's screens approve through these endpoints and the methods of the store, and put approvals back through the
# ones named `restore`: calling one is approving.
APPROVE_API = re.compile(r"/api/[\w-]+/(?:approve|restore-approvals)|\.(?:approve(?:_term)?|restore_approvals)\(")


def writes_approvals(tool_name: str, tool_input: dict) -> bool:
    if tool_name == "Bash":
        command = shell.without_text_bodies(str(tool_input.get("command") or ""))
        return bool(SHELL_REDIRECT.search(command)) or any(
            APPROVALS in step and SHELL_WRITE.search(step) for step in SHELL_STEP.split(command)) or any(
            Path(path).name == Path(APPROVALS).name for path in shell.written_paths(command)) or any(
            Path(destination).name == Path(APPROVALS).name or Path(destination).name == ".kulmine"
            for _, destination in shell.copies(command)) or bool(APPROVE_API.search(command))
    return Path(str(tool_input.get("file_path") or "")).as_posix().endswith(APPROVALS)


def deny_reason() -> str:
    """The rule on approvals, as the reason the agent reads when the write is denied."""
    return f"kulmine: APPROVAL001 {text_of('APPROVAL001')}"


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if isinstance(event, dict) and writes_approvals(str(event.get("tool_name")), event.get("tool_input") or {}):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": deny_reason()}}))


if __name__ == "__main__":
    main()
