#!/usr/bin/env python3
"""Deny an `AskUserQuestion` call with two or more questions: they belong in an interview page, one at a time.

`PreToolUse` on `AskUserQuestion`. Silent with `KULMINE_STYLE=off`.
"""

import json
import os
import sys

REASON = ("kulmine: two or more questions for the user go in a page, one question at a time: ask them with "
          "`kulmine:interviewing`, or ask only the one question you need now.")


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    questions = ((event.get("tool_input") or {}) if isinstance(event, dict) else {}).get("questions")
    if isinstance(questions, list) and len(questions) >= 2:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": REASON}}))


if __name__ == "__main__":
    main()
