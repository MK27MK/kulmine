#!/usr/bin/env python3
"""Check the notes the agent writes for itself in its branch of the KB against `hooks/kb/rules.md`.

`PostToolUse` on `Edit|Write|Bash`: the note an edit wrote, or the notes in the commits a command made in the AI copy, the
folder of the agent's branch. The commits also show the notes a script wrote, absent from the command's own words. Only
the agent's own notes count (`agent_notes.kind_of`).

Code checks the place, the frontmatter, the links, the lengths and the phases of a skill note first
(`agent_notes.measured_faults`). A skill note without those faults goes to a model judge (`SKILL_NOTE_JUDGE`), and the next version is checked by code alone
for the words the judge quoted, as in `hooks/judge/judge_text.py`. A version already checked is skipped when a commit brings it back. After `MAX_BLOCKS_PER_NOTE`
blocks in a turn the note passes, and its open faults go to the log of `judge_text.py`. A skill note without faults gets
a reminder, once a turn: only its effect on another task shows whether it helps. The words of a skill note the user wrote
stay out of the judge's reach.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
for folder in ("kb", "judge", "git", "."):
    sys.path.insert(0, str(HOOKS / folder))
import agent_notes  # noqa: E402
from agent_notes import ai_copy, kb  # noqa: E402
from judge_text import (broken_rule, judged_violations, load_state, log_unresolved, save_state, state_path,  # noqa: E402
                        still_open)
from judges import SKILL_NOTE_JUDGE  # noqa: E402
from note_commits import START_DELAY_SECONDS, called_at, created_since, made_by  # noqa: E402
from repository import checkouts_of, git  # noqa: E402
from transcript import turn_id  # noqa: E402

MAX_BLOCKS_PER_NOTE = 3
REASON = ("kulmine: rewrite the notes you just wrote in your branch of the KB, by the rules in {rules}:\n\n{faults}")
TRIAL = ("kulmine: you wrote {notes}. When a skill note closes a learning phase, try it on another task before you finish, by "
         "\"Skill note\" in {learning_phase}.")
LEARNING_PHASE = HOOKS.parent / "skills" / "self-improvement" / "skill-notes" / "learning.md"


def committed_files(event: dict, copy: Path) -> list[Path]:
    """The files in the commits this command made in the AI copy, merges left out: they bring in the user's notes."""
    command = str((event.get("tool_input") or {}).get("command") or "")
    if copy not in checkouts_of(command, str(event.get("cwd") or os.getcwd())):
        return []
    command_start = called_at(event) or time.time() - (event.get("duration_ms") or 0) / 1000 - START_DELAY_SECONDS
    command_output = json.dumps(event.get("tool_response"), ensure_ascii=False)
    shas = [commit.sha for commit in made_by(command, command_output, created_since(copy, command_start))]
    names = git(copy, "show", "--format=", "--name-only", "--diff-merges=off", "-z", *shas) if shas else ""
    return [copy / name for name in dict.fromkeys((names or "").split("\0")) if name.strip()]


def open_faults(markdown: str, kind: str, note: str, copy: Path, record: dict) -> list[str]:
    """The faults to send back for this version of the note. Updates the violations `record` keeps for the next one."""
    faults = agent_notes.measured_faults(markdown, kind, note, copy)
    if faults or kind != agent_notes.SKILL_NOTE or agent_notes.is_users(markdown):
        return faults
    if record["violations"]:
        record["violations"] = still_open(record["violations"], markdown)
    elif record["n_of_blocks"] < MAX_BLOCKS_PER_NOTE:
        record["violations"] = judged_violations(SKILL_NOTE_JUDGE, {"note": markdown}, markdown)
    return [f"\"{violation['quote']}\" breaks {broken_rule(violation)}: " +
            (f"write \"{violation['rewrite']}\"." if violation["rewrite"].strip() else "cut it.")
            for violation in record["violations"]]


def faults_by_note(event: dict, copy: Path, state: dict) -> dict[str, list[str]]:
    """The faults to send back for each note this call wrote, an empty list for a note without any. Updates `state`."""
    is_command = event.get("tool_name") == "Bash"
    files = committed_files(event, copy) if is_command else [Path(str((event.get("tool_input") or {}).get("file_path") or ""))]
    faults_to_send = {}
    for note in files:
        kind = agent_notes.kind_of(note)
        if not kind:
            continue
        markdown = note.read_text(encoding="utf-8", errors="replace")
        record = state.setdefault("records", {}).setdefault(str(note.resolve()), {"n_of_blocks": 0, "violations": []})
        version = hashlib.sha256(markdown.encode()).hexdigest()
        if record.get("checked_version") == version:
            continue
        record["checked_version"] = version
        path_in_copy = note.resolve().relative_to(copy).as_posix()
        faults = open_faults(markdown, kind, path_in_copy, copy, record)
        if faults and record["n_of_blocks"] >= MAX_BLOCKS_PER_NOTE:
            log_unresolved(event, str(note), [{"fault": fault} for fault in faults])
            continue
        record["n_of_blocks"] += bool(faults)
        faults_to_send[path_in_copy] = faults
    return faults_to_send


def hook_output(faults: dict[str, list[str]], state: dict) -> dict | None:
    """The answer to Claude Code: a block with the faults, else the reminder to try the skill note, once a turn for each
    note. Updates `state`."""
    listed_faults = "\n".join(f"- `{note}`: {fault}" for note, note_faults in faults.items() for fault in note_faults)
    if listed_faults:
        return {"decision": "block", "reason": REASON.format(rules=HOOKS / "kb" / "rules.md", faults=listed_faults)}
    reminded_notes = state.setdefault("reminded_notes", [])
    notes_to_try = [note for note in faults
                    if note not in reminded_notes and Path(note).name != kb.RESOURCES]
    if not notes_to_try:
        return None
    reminded_notes += notes_to_try
    reminder = TRIAL.format(notes=", ".join(f"`{note}`" for note in notes_to_try), learning_phase=LEARNING_PHASE)
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": reminder}}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if connected_kb is None or not event.get("session_id"):
        return
    state_file = state_path("kb-judge", event["session_id"])
    state = load_state(state_file, turn_id(event.get("transcript_path")))
    answer = hook_output(faults_by_note(event, ai_copy.copy_path(connected_kb.resolve()), state), state)
    if save_state(state_file, state) and answer:
        print(json.dumps(answer, ensure_ascii=False))


if __name__ == "__main__":
    main()
