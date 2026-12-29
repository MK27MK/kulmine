#!/usr/bin/env python3
"""Judge the text the agent writes into a file, once, and then only check that the findings are gone.

`PostToolUse` on `Edit|Write`: the text the edit added (`EDIT_JUDGE`, or `HARNESS_EDIT_JUDGE` for a harness file),
per file, with the file's name when the call creates an agent hook. The hook skips throwaway code
(`is_scratch`), the files other than Markdown, HTML and code, and the notes the agent keeps for itself in the user's
KB (`is_agent_note`). Of a JSON file the judge reads the texts for a person (`hooks/writing/readable_texts.py`), and an
edit without one costs no judgment.

A judge that keeps no state meets every fix as new text and can find a new fault in each one. Every fix is a tool
call, so Claude Code's own cap on blocks never ends that loop. Here, per file and turn (`turn_id`):

1. A text with no open findings goes to a model judge (`judges.py`, through `call_judge.py`). Each violation comes
   back with its quote; the hook drops a quote missing from the judged text, since nobody can locate it to fix it.
2. While a file has open findings, its next version is a fix: code checks which quotes are still in it and sends back
   only those. No model runs and nothing new is raised.
3. The hook blocks a file at most `MAX_BLOCKS_PER_FILE` times per turn, and the judge reviews it again only while it
   has blocks left. Findings still present after the last block go to `~/.kulmine/text-unresolved.jsonl`
   (`UNRESOLVED_LOG`), and the text passes.

A judge that fails lets the text pass.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS / "judge"))
sys.path.insert(0, str(HOOKS / "verify"))
sys.path.insert(0, str(HOOKS / "instructions"))
sys.path.insert(0, str(HOOKS / "writing"))
import hook_rules  # noqa: E402
from call_judge import ask_judge  # noqa: E402
from code_snapshot import CODE_SUFFIXES  # noqa: E402
from harness_files import is_harness_file  # noqa: E402
from judges import EDIT_JUDGE, HARNESS_EDIT_JUDGE, judge_prompt  # noqa: E402
from readable_texts import JSON_SUFFIXES, readable_texts  # noqa: E402
from repository import is_scratch  # noqa: E402
from transcript import turn_id  # noqa: E402

MAX_BLOCKS_PER_FILE = 2
# The files a person reads as text, which HTML is before it is code.
PROSE_SUFFIXES = {".md", ".markdown", ".mdx", ".html", ".htm"}
UNRESOLVED_LOG = Path.home() / ".kulmine" / "text-unresolved.jsonl"
VIOLATIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "violations": {"type": "array", "items": {
            "type": "object",
            "properties": {"quote": {"type": "string"}, "rule": {"type": "string"}, "rewrite": {"type": "string"}},
            "required": ["quote", "rule", "rewrite"]}},
    },
    "required": ["ok"],
}
EDIT_REASON = "kulmine: fix the text you just wrote in {target} with another edit:\n\n{violations}"


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def agent_hook_name(file_path: str) -> str:
    """The file's name when it is a code file among agent hooks, else "". Agent hooks live in `.claude/hooks/` or, in a
    plugin, beside or below its `hooks.json`; a React hook lives in another `hooks/` folder."""
    file = Path(file_path)
    is_test = file.name.startswith("test_") or ".test." in file.name
    is_in_hooks_folder = any(folder.name == "hooks" and (folder.parent.name == ".claude" or (folder / "hooks.json").is_file())
                             for folder in file.parents)
    return file.name if is_in_hooks_folder and file.suffix.lower() in CODE_SUFFIXES and not is_test else ""


def new_hook_name(event: dict) -> str:
    """The name of the agent hook's file this call created, or "" for any other call."""
    if event.get("tool_name") != "Write" or (event.get("tool_response") or {}).get("type") == "update":
        return ""
    return agent_hook_name(str((event.get("tool_input") or {}).get("file_path") or ""))


def judged_json_edit(event: dict) -> tuple[dict, str, str, str] | None:
    """`judged_call` for an edit of a JSON file: the judged text is the texts for a person the edit added."""
    tool_input = event.get("tool_input") or {}
    file_path = str(tool_input.get("file_path") or "")
    if is_scratch(file_path, Path(event.get("cwd") or os.getcwd()).resolve()):
        return None
    try:
        file_text = Path(file_path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        file_text = ""
    texts_before = set(readable_texts(file_path, str(tool_input.get("old_string") or "")))
    added_text = str(tool_input.get("new_string") or tool_input.get("content") or "")
    added_texts = [text for text in readable_texts(file_path, added_text, file_text) if text not in texts_before]
    if not added_texts:
        return None
    return EDIT_JUDGE, file_path, "\n".join(added_texts), "\n".join(readable_texts(file_path, file_text))


def is_agent_note(note: Path) -> bool:
    """Whether the file is a note the agent keeps for itself in the user's KB: `hooks/kb/check_agent_notes.py` checks it
    against rules of its own."""
    # Loading this module takes 70 ms, and most calls touch no note.
    sys.path.insert(0, str(HOOKS / "kb"))
    from agent_notes import kind_of  # noqa: PLC0415
    return bool(kind_of(note))


def judged_call(event: dict) -> tuple[dict, str, str, str] | None:
    """The judge, the file, the judged text and the text a fix is checked against, or None for an edit no judge reads."""
    tool_input = event.get("tool_input") or {}
    file_path = str(tool_input.get("file_path") or "")
    suffix, session_folder = Path(file_path).suffix.lower(), Path(event.get("cwd") or os.getcwd()).resolve()
    if suffix in JSON_SUFFIXES:
        return judged_json_edit(event)
    if suffix not in PROSE_SUFFIXES and (suffix not in CODE_SUFFIXES or is_scratch(file_path, session_folder)):
        return None
    if suffix == ".md" and is_agent_note(Path(file_path)):
        return None
    added_text = str(tool_input.get("new_string") if event.get("tool_name") == "Edit" else tool_input.get("content") or "")
    try:
        file_text = Path(file_path).read_text(encoding="utf-8")
    except OSError:
        file_text = ""
    # A fix of a hook's name is a new file, so the finding stays open while the agent keeps editing the old file.
    return (HARNESS_EDIT_JUDGE if is_harness_file(file_path) else EDIT_JUDGE, file_path,
            f"{new_hook_name(event)}\n{added_text}", f"{agent_hook_name(file_path)}\n{file_text}")


def state_path(judge_name: str, session: str) -> Path:
    plugin_data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return plugin_data / judge_name / (re.sub(r"[^\w-]", "_", session) + ".json")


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


def broken_rule(violation: dict) -> str:
    """The rule a violation breaks: the id the judge named, with the rule's text, or the judge's own words without a known id."""
    named_rule = str(violation["rule"])
    id_match = hook_rules.ID.search(named_rule)
    rule_text = hook_rules.text_of(id_match[0]) if id_match else ""
    return f'{id_match[0]} ("{rule_text}")' if rule_text else f'"{named_rule}"'


def listed(violations: list[dict]) -> str:
    return "\n".join(f"- \"{violation['quote']}\" breaks {broken_rule(violation)}: write \"{violation['rewrite']}\"."
                     for violation in violations)


def call_seen_by_judge(event: dict) -> dict:
    """The part of the tool call the judge reads."""
    hook_name = new_hook_name(event)
    return {**({"new_hook_name": hook_name} if hook_name else {}), "tool_name": event.get("tool_name"),
            "tool_input": event.get("tool_input")}


def judged_violations(judge: dict, judge_input: dict, judged_text: str) -> list[dict]:
    """The violations the judge finds in `judge_input`, each with a quote found in `judged_text`."""
    prompt = judge_prompt(judge).replace("$ARGUMENTS", json.dumps(judge_input, ensure_ascii=False))
    verdict = ask_judge(prompt, VIOLATIONS_SCHEMA)
    if not verdict or verdict["ok"]:
        return []
    return still_open([violation for violation in verdict.get("violations") or []
                       if isinstance(violation, dict) and flat(str(violation.get("quote", "")))], judged_text)


def still_open(violations: list[dict], text: str) -> list[dict]:
    """The violations whose quote is in the text."""
    flat_text = flat(text)
    return [violation for violation in violations if flat(str(violation["quote"])) in flat_text]


def log_unresolved(event: dict, target: str, violations: list[dict]) -> None:
    """Append the violations to `UNRESOLVED_LOG`; a log that cannot be written loses the line, never lets a crash
    replace the hook's answer."""
    try:
        UNRESOLVED_LOG.parent.mkdir(parents=True, exist_ok=True)
        with UNRESOLVED_LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"at": time.time(), "session_id": event.get("session_id"),
                                  "event": event.get("hook_event_name"), "target": target,
                                  "violations": violations}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def open_violations(event: dict, state: dict) -> tuple[str, list[dict]] | None:
    """The file and the violations to send back for it, or None when the text passes. Updates `state`."""
    call = judged_call(event)
    if not call:
        return None
    judge, file_path, judged_text, checked_text = call
    record = state.setdefault("record_by_file", {}).setdefault(file_path, {"violations": [], "n_of_blocks": 0})
    if record["violations"]:
        record["violations"] = still_open(record["violations"], checked_text)
    elif record["n_of_blocks"] < MAX_BLOCKS_PER_FILE:
        record["violations"] = judged_violations(judge, call_seen_by_judge(event), judged_text)
    if not record["violations"]:
        return None
    if record["n_of_blocks"] >= MAX_BLOCKS_PER_FILE:
        log_unresolved(event, file_path, record["violations"])
        record["violations"] = []
        return None
    record["n_of_blocks"] += 1
    return file_path, record["violations"]


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or not event.get("session_id"):
        return
    state_file = state_path("text-judge", event["session_id"])
    state = load_state(state_file, turn_id(event.get("transcript_path")))
    found = open_violations(event, state)
    if save_state(state_file, state) and found:
        file_path, violations = found
        reason = EDIT_REASON.format(target=file_path, violations=listed(violations))
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


if __name__ == "__main__":
    main()
