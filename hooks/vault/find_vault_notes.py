#!/usr/bin/env python3
"""Hand the agent the user's Obsidian notes on the subject of each message.

`UserPromptSubmit`: searches the notes of the connected vault, outside the folders it skips, for the words the user typed
(`vault.search`, which ranks each note's title and text with BM25, the standard full-text relevance formula) and puts the paths of the best matches in the context, with the
instruction to read them before answering. A message whose words match no note adds nothing. Silent with no vault
connected or with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import vault  # noqa: E402

CONTEXT = ("The user's Obsidian notes on this message, best match first (`kulmine vault search`), each with its summary "
           "when it has one. Read the ones on the subject before you answer: build on what they show the user knows, call each thing by the user's word for it, and link "
           "the note instead of re-explaining it.\n{paths}")


def context(connected_vault: Path, prompt: str) -> str:
    matches = vault.search(connected_vault, prompt)
    if not matches:
        return ""
    lines = []
    for match in matches:
        note_summary = vault.summary(connected_vault, match["path"])
        lines.append(f"- {connected_vault / match['path']}" + (f": {note_summary}" if note_summary else ""))
    return CONTEXT.format(paths="\n".join(lines))


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_vault = vault.connected()
    if payload.get("hook_event_name") != "UserPromptSubmit" or connected_vault is None:
        return
    notes_context = context(connected_vault, str(payload.get("prompt") or ""))
    if notes_context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": notes_context}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
