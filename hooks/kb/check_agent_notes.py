#!/usr/bin/env python3
"""Check the notes the agent writes for itself in its branch of the KB against the rules on them (`NOTE_RULES`).

`PostToolUse` on `Edit|Write|Bash`: the note an edit wrote, or the notes in the commits a command made in the AI copy, the
folder of the agent's branch. The commits also show the notes a script wrote, absent from the command's own words. Only
the agent's own notes count (`agent_notes.kind_of`).

Code checks the place, the frontmatter and the links of a KB skill, and the uses of a `0-resources` note
(`agent_notes.measured_faults`, with the id of each broken rule: `KB001`, `KB003`, `KB005`, `KB009`, `KB018`).
The text of a KB skill is free: its results judge it. A version already checked is skipped when a commit brings it
back. After `MAX_BLOCKS_PER_NOTE` blocks in a turn the note passes, and its open faults go to `UNRESOLVED_LOG`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
for folder in ("kb", "git", "."):
    sys.path.insert(0, str(HOOKS / folder))
import agent_notes  # noqa: E402
from agent_notes import ai_copy, kb  # noqa: E402
from note_commits import command_start, created_since, made_by  # noqa: E402
from repository import checkouts_of, git  # noqa: E402
from transcript import turn_id  # noqa: E402

MAX_BLOCKS_PER_NOTE = 3
REASON = ("kulmine: rewrite the notes you just wrote in your branch of the KB, by the rules in {rules}:\n\n{faults}")
SELF_IMPROVEMENT = HOOKS.parent / "skills" / "self-improvement"
NOTE_RULES = (SELF_IMPROVEMENT / "learning" / "kb-skill.md", SELF_IMPROVEMENT / "kb" / "resources.md")
UNRESOLVED_LOG = Path.home() / ".kulmine" / "notes-unresolved.jsonl"


def state_path(session: str) -> Path:
    plugin_data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return plugin_data / "kb-judge" / (re.sub(r"[^\w-]", "_", session) + ".json")


def load_state(state_file: Path, turn: str | None) -> dict:
    try:
        state = json.loads(state_file.read_text())
    except (OSError, ValueError):
        state = {}
    return state if turn and state.get("turn") == turn else {"turn": turn}


def save_state(state_file: Path, state: dict) -> bool:
    """Whether `state` was saved: a hook that cannot count its blocks never blocks."""
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps(state))
    except OSError:
        return False
    return True


def log_unresolved(session: str, note: Path, faults: list[str]) -> None:
    """Append the faults to `UNRESOLVED_LOG`; a log that cannot be written loses the line, never lets a crash replace the
    hook's answer."""
    try:
        UNRESOLVED_LOG.parent.mkdir(parents=True, exist_ok=True)
        with UNRESOLVED_LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"at_epoch_s": time.time(), "session_id": session, "note": str(note), "faults": faults},
                                 ensure_ascii=False) + "\n")
    except OSError:
        pass


def committed_files(event: dict, copy: Path) -> list[Path]:
    """The files in the commits this command made in the AI copy, merges left out: they bring in the user's notes."""
    command = str((event.get("tool_input") or {}).get("command") or "")
    if copy not in checkouts_of(command, str(event.get("cwd") or os.getcwd())):
        return []
    command_output = json.dumps(event.get("tool_response"), ensure_ascii=False)
    shas = [commit.sha for commit in made_by(command, command_output, created_since(copy, command_start(event)))]
    names = git(copy, "show", "--format=", "--name-only", "--diff-merges=off", "-z", *shas) if shas else ""
    return [copy / name for name in dict.fromkeys((names or "").split("\0")) if name.strip()]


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
        record = state.setdefault("records", {}).setdefault(str(note.resolve()), {"n_of_blocks": 0})
        version = hashlib.sha256(markdown.encode()).hexdigest()
        if record.get("checked_version") == version:
            continue
        record["checked_version"] = version
        path_in_copy = note.resolve().relative_to(copy).as_posix()
        faults = agent_notes.measured_faults(markdown, kind, path_in_copy, copy)
        if not faults:
            continue
        if record["n_of_blocks"] >= MAX_BLOCKS_PER_NOTE:
            log_unresolved(event["session_id"], note, faults)
            continue
        record["n_of_blocks"] += 1
        faults_to_send[path_in_copy] = faults
    return faults_to_send


def hook_output(faults: dict[str, list[str]]) -> dict | None:
    """The answer to Claude Code: a block with the faults."""
    if not faults:
        return None
    listed_faults = "\n".join(f"- `{note}`: {fault}" for note, note_faults in faults.items() for fault in note_faults)
    return {"decision": "block", "reason": REASON.format(rules=" and ".join(map(str, NOTE_RULES)), faults=listed_faults)}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if connected_kb is None or not event.get("session_id"):
        return
    state_file = state_path(event["session_id"])
    state = load_state(state_file, turn_id(event.get("transcript_path")))
    answer = hook_output(faults_by_note(event, ai_copy.copy_path(connected_kb.resolve()), state))
    if save_state(state_file, state) and answer:
        print(json.dumps(answer, ensure_ascii=False))


if __name__ == "__main__":
    main()
