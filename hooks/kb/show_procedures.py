#!/usr/bin/env python3
"""Tell a new session the procedures in the user's knowledge base (KB), each with the job it covers.

`SessionStart`: lists the meta-task notes (`meta-task/`) with their summaries, as Claude Code lists the skills with their
descriptions. The agent picks the one for a message by its meaning. Its words alone miss it: "the cards must scroll on
their own" asks for an animation in other words. Silent with no KB connected or no procedure in it. A cloud session has
no KB yet at its start, so `open_cloud_kb.py` adds the list once the KB is there.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from procedures import every_procedure, kb, line_of  # noqa: E402
from settings import is_cloud_session  # noqa: E402

CONTEXT = ("The procedures in the user's KB, each with the job it covers. When a message asks for one of these jobs or a part "
           "of one, in any words, read its note first and carry the job out by it. Several may fit: read first the one for "
           "the thing the user wants changed (the words, the look, the movement, the structure). A message on any other "
           "job, or with only a question, needs none.\n{procedures}")


def listed_procedures(connected_kb: Path) -> str:
    """The text for the agent, or "" when the KB holds no procedure."""
    procedures = every_procedure(connected_kb)
    return CONTEXT.format(procedures="\n".join(map(line_of, procedures))) if procedures else ""


def main() -> None:
    try:
        session_start = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if session_start.get("hook_event_name") != "SessionStart" or connected_kb is None or is_cloud_session():
        return
    if procedures := listed_procedures(connected_kb):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": procedures}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
