#!/usr/bin/env python3
"""Tell the agent which Linear tools reach the project's own workspace, or that the user must connect it.

`SessionStart` and `SubagentStart`: the status `skills/issue-tracking/scripts/linear.py` reports for the project, such
as the `mcp__linear-<workspace>__*` tools to use, or `kulmine linear` to connect the workspace. Silent for a project
without a tracker and with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "skills" / "issue-tracking" / "scripts"))
import linear  # noqa: E402
from inject_languages import project  # noqa: E402

EVENTS = {"SessionStart", "SubagentStart"}


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "")
        cwd = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    if event not in EVENTS:
        return
    tracker_status = linear.status(project(cwd))
    if tracker_status:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": tracker_status}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
