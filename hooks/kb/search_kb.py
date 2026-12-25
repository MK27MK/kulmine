#!/usr/bin/env python3
"""Hand the agent the notes of the user's KB on the subject of each message, and its own notes on it from its branch of
the KB.

`UserPromptSubmit`: searches the notes of the connected KB, outside the folders it skips, for the words the user typed
(`kb.search`, which ranks each note's title and text with BM25, the standard full-text relevance formula) and puts the paths of the best matches in the context, with the
instruction to read them before answering. Below them come the notes the agent added or changed on its own branch, in the AI copy
(`kb.search` with `agents`), marked as weaker than the user's, and the `0-resources` note of the best match's field, whose
name rarely holds the words of a message. A message whose words match no note adds nothing. Silent with no KB connected.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import kb  # noqa: E402
import kb_version  # noqa: E402

CONTEXT = ("The notes of the user's KB on this message, best match first (`kulmine kb search`), each with its summary "
           "when it has one. Read the ones on the subject before you answer: build on what they show the user knows, call each thing by the user's word for it, and link "
           "the note instead of re-explaining it.\n{paths}")
AGENT_CONTEXT = ("Your own notes on this message, from your branch of the user's KB (the AI copy, `kulmine kb ai "
                 "path`): an earlier session wrote them and the user approved none. Follow the ones that fit this "
                 "task, below the user's notes, and check a claim against its source before you build on it.\n"
                 "{paths}")

RESOURCES_CONTEXT = ("The resources of this field's professionals (tools, guides, finished works, communities, people), by "
                     "phase of the work. Read them before you pick one for the work:\n- {note}")
RESOURCES = "0-resources.md"


def listed(folder: Path, matches: list[dict]) -> str:
    lines = []
    for match in matches:
        note_summary = kb.summary(folder, match["path"])
        lines.append(f"- {folder / match['path']}" + (f": {note_summary}" if note_summary else ""))
    return "\n".join(lines)


def notes_on(connected_kb: Path, prompt: str, agents: bool) -> list[dict]:
    """The notes on the message. One word is a command ("continua") unless it is a whole name of a note."""
    matches = kb.search(connected_kb, prompt, agents=agents)
    is_one_word = len(kb.name_words(prompt)) <= 1
    return [match for match in matches if not is_one_word or match["name_match"] == 1]


def resources_note(connected_kb: Path, matches: list[dict]) -> Path | None:
    """The `0-resources` note of the narrowest field around the best match, the agent's version first. None when the
    matches already list it."""
    listed_paths = {match["path"] for match in matches}
    for folder in kb_version.parents(matches[0]["path"]):
        path = (Path(folder) / RESOURCES).as_posix()
        for root in (ai_copy.copy_path(connected_kb), connected_kb):
            if (root / path).is_file():
                return None if path in listed_paths else root / path
    return None


def context(connected_kb: Path, prompt: str) -> str:
    blocks = []
    matches = notes_on(connected_kb, prompt, agents=False)
    if matches:
        blocks.append(CONTEXT.format(paths=listed(connected_kb, matches)))
    agent_matches = notes_on(connected_kb, prompt, agents=True)
    if agent_matches:
        blocks.append(AGENT_CONTEXT.format(paths=listed(ai_copy.copy_path(connected_kb), agent_matches)))
    listed_matches = matches + agent_matches
    if listed_matches and (note := resources_note(connected_kb, listed_matches)):
        blocks.append(RESOURCES_CONTEXT.format(note=note))
    return "\n\n".join(blocks)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if payload.get("hook_event_name") != "UserPromptSubmit" or connected_kb is None:
        return
    notes_context = context(connected_kb, str(payload.get("prompt") or ""))
    if notes_context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": notes_context}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
