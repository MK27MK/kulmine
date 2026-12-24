#!/usr/bin/env python3
"""Hand the agent the user's Obsidian notes on the subject of each message, and its own notes on it from its branch of
the vault.

`UserPromptSubmit`: searches the notes of the connected vault, outside the folders it skips, for the words the user typed
(`vault.search`, which ranks each note's title and text with BM25, the standard full-text relevance formula) and puts the paths of the best matches in the context, with the
instruction to read them before answering. Below them come the notes the agent added or changed on its own branch, in the AI copy
(`vault.search` with `agents`), marked as weaker than the user's. A message whose words match no note adds nothing. Silent with
no vault connected.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import vault  # noqa: E402

CONTEXT = ("The user's Obsidian notes on this message, best match first (`kulmine vault search`), each with its summary "
           "when it has one. Read the ones on the subject before you answer: build on what they show the user knows, call each thing by the user's word for it, and link "
           "the note instead of re-explaining it.\n{paths}")
AGENT_CONTEXT = ("Your own notes on this message, from your branch of the user's vault (the AI copy, `kulmine vault ai "
                 "path`): an earlier session wrote them and the user approved none. Follow the ones that fit this "
                 "task, below the user's notes, and check a claim against its source before you build on it.\n"
                 "{paths}")


def listed(folder: Path, matches: list[dict]) -> str:
    lines = []
    for match in matches:
        note_summary = vault.summary(folder, match["path"])
        lines.append(f"- {folder / match['path']}" + (f": {note_summary}" if note_summary else ""))
    return "\n".join(lines)


def notes_on(connected_vault: Path, prompt: str, agents: bool) -> list[dict]:
    """The notes on the message. One word is a command ("continua") unless it is a whole name of a note."""
    matches = vault.search(connected_vault, prompt, agents=agents)
    is_one_word = len(vault.name_words(prompt)) <= 1
    return [match for match in matches if not is_one_word or match["name_match"] == 1]


def context(connected_vault: Path, prompt: str) -> str:
    blocks = []
    matches = notes_on(connected_vault, prompt, agents=False)
    if matches:
        blocks.append(CONTEXT.format(paths=listed(connected_vault, matches)))
    agent_matches = notes_on(connected_vault, prompt, agents=True)
    if agent_matches:
        blocks.append(AGENT_CONTEXT.format(paths=listed(ai_copy.copy_path(connected_vault), agent_matches)))
    return "\n\n".join(blocks)


def main() -> None:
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
