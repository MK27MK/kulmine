#!/usr/bin/env python3
"""Deny a shell command that publishes a text with an em dash.

`PreToolUse` on `Bash`: the text of a `git commit`, `merge` or `tag`, or of a `gh pr`, `gh issue` or `gh release`, as the
command spells it out (`hooks/shell.py`). `check_written_text.py` checks the text of an edit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shell  # noqa: E402

PUBLISHING_SUBCOMMANDS = {"git": {"commit", "merge", "tag"}, "gh": {"pr", "issue", "release"}}
EM_DASH_REASON = ("kulmine: TEXT014 The text this command publishes uses an em dash. Rewrite it, then "
                  "run the command again, without mentioning this check.")


def is_publishing(words: list[str]) -> bool:
    return bool(PUBLISHING_SUBCOMMANDS.get(Path(words[0]).name, set()) & set(words))


def published_em_dash(command: str) -> bool:
    """Whether a commit message or a pull request or issue text in the command has an em dash."""
    return any("\u2014" in word for words in shell.invocations(command) if is_publishing(words) for word in words[1:])


def main() -> None:
    try:
        command = str((json.load(sys.stdin).get("tool_input") or {}).get("command") or "")
    except (ValueError, AttributeError):
        return
    if published_em_dash(command):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": EM_DASH_REASON}}))


if __name__ == "__main__":
    main()
