#!/usr/bin/env python3
"""Tell a new session the skill notes in the user's knowledge base (KB), each with the tasks it is for.

`SessionStart`: lists the skills of the KB with their descriptions and paths, the catalog the Agent Skills standard asks
of a client whose agent reads files (https://agentskills.io/client-implementation/adding-skills-support). Claude Code
lists by itself only the skills in its own folders and in the plugins. The agent picks the one for a message by its meaning.
Its words alone miss it: "the cards must scroll on their own" asks for an animation in other words. Silent with no KB
connected or no skill note in it. A cloud session has
no KB yet at its start, so `open_cloud_kb.py` adds the list once the KB is there.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from matching_skill_notes import every_skill_note, kb, line_of  # noqa: E402
from settings import is_cloud_session  # noqa: E402

CONTEXT = ("The skill notes in the user's KB, each with its description: skills in the Agent Skills format, which you open by "
           "reading the file at the path, not with the Skill tool. When a message asks for one of these tasks or a part of one, "
           "in any words, read its note first and carry the task out by it. Several may fit: read first the one for the thing "
           "the user wants changed (the words, the look, the movement, the structure). A message on any other task, or with "
           "only a question, needs none.\n{skill_notes}")


def listed_skill_notes(connected_kb: Path) -> str:
    """The text for the agent, or "" when the KB holds no skill note."""
    skill_notes = every_skill_note(connected_kb)
    return CONTEXT.format(skill_notes="\n".join(map(line_of, skill_notes))) if skill_notes else ""


def main() -> None:
    try:
        session_start = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if session_start.get("hook_event_name") != "SessionStart" or connected_kb is None or is_cloud_session():
        return
    if catalog := listed_skill_notes(connected_kb):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": catalog}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
