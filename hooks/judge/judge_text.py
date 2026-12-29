#!/usr/bin/env python3
"""Judge the text the agent writes into a file or publishes, once, and then only check that the findings are gone.

Two events:

- `PostToolUse` on `Edit|Write`: the text the edit added (`EDIT_JUDGE`, or `HARNESS_EDIT_JUDGE` for a harness file),
  per file, with the file's name when the call creates an agent hook. The hook skips throwaway code
  (`is_scratch`), the files other than Markdown, HTML and code, and the notes the agent keeps for itself in the user's
  KB (`is_agent_note`). Of a JSON file the judge reads the texts for a person (`hooks/writing/readable_texts.py`), and an
  edit without one costs no judgment.
- `PreToolUse` on a Bash `git commit|merge|tag` or `gh pr|issue|release`, and on the MCP tools the matcher in
  `hooks/hooks.json` names, which write an issue, a comment, a document or an update: the text the call will publish
  (`PUBLISH_JUDGE`), per text: a turn may open many issues, so the call after a refusal is a rewrite only when it keeps
  the refused words (`MIN_LIKENESS`). A block here denies the call. Of an MCP call only `PROSE_FIELDS` are judged, with
  the `name` of `ENTITIES_WITH_NAMES`, and of a patch only the lines it adds, since the agent did not write the rest in
  this call.

A judge that keeps no state meets every fix as new text and can find a new fault in each one. Every fix is a tool
call, so Claude Code's own cap on blocks never ends that loop. Here, per file or published text and turn (`turn_id`):

1. A text with no open findings goes to a model judge (`judges.py`, through `call_judge.py`). Each violation comes
   back with its quote; the hook drops a quote missing from the judged text, since nobody can locate it to fix it.
2. While a file or a refused text has open findings, its next version is a fix: code checks which quotes are still in
   it (the file for an edit, the new call's text for a publish) and sends back only those. No model runs and nothing
   new is raised.
3. The hook blocks a file or a text at most `MAX_BLOCKS_PER_TARGET` times per turn, and the judge reviews it again
   only while it has blocks left. Findings still present after the last block go to `~/.kulmine/text-unresolved.jsonl`
   (`UNRESOLVED_LOG`), and the text passes.

A judge that fails lets the text pass.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from difflib import SequenceMatcher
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
from judges import EDIT_JUDGE, HARNESS_EDIT_JUDGE, PUBLISH_JUDGE, judge_prompt  # noqa: E402
from readable_texts import JSON_SUFFIXES, readable_texts  # noqa: E402
from repository import is_scratch  # noqa: E402
from transcript import turn_id  # noqa: E402

MAX_BLOCKS_PER_TARGET = 2
# The share of words a refused text and its rewrite have in common. In 151 refusals of real sessions the rewrites start
# at 0.55, and the texts published in between end at 0.34.
MIN_LIKENESS = 0.45
# The files a person reads as text, which HTML is before it is code.
PROSE_SUFFIXES = {".md", ".markdown", ".mdx", ".html", ".htm"}
PUBLISHING_COMMAND = re.compile(r"(?:^|[;&|(]\s*)(git\s+(?:commit|merge|tag)|gh\s+(?:pr|issue|release))\b")
# The fields of an MCP call that hold prose, at any depth. The others hold ids, states and quotes of existing text.
PROSE_FIELDS = {"title", "description", "body", "content", "formFieldValues"}
# Linear calls the title of these three `name`. The names of labels, states and icons hold no prose.
ENTITIES_WITH_NAMES = ("Project", "ProjectMilestone", "Initiative")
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
PUBLISH_REASON = "kulmine: rewrite the text, then call the tool again:\n\n{violations}"


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def added_lines(patch: str) -> str:
    """The lines a v4a patch adds, without their `+`."""
    return "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))


def prose_in(value: object) -> str:
    """Every string inside a prose field, one per line. Linear's updates give a field as a list of operations
    (`{"type": "patch" | "replace" | "set" | "prepend" | "append", "value": ...}`): only their values are prose."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("type"), str) and isinstance(value.get("value"), str):
        return added_lines(value["value"]) if value["type"] == "patch" else value["value"]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return "\n".join(filter(None, map(prose_in, value)))
    return ""


def published_prose(tool_input: object, prose_fields: set[str]) -> list[str]:
    """The text of each of the `prose_fields` in an MCP call's input, in call order."""
    if isinstance(tool_input, list):
        return [text for element in tool_input for text in published_prose(element, prose_fields)]
    if not isinstance(tool_input, dict):
        return []
    texts = []
    for field, value in tool_input.items():
        if field != "icon":
            texts += [prose_in(value)] if field in prose_fields else published_prose(value, prose_fields)
    return [text for text in texts if text.strip()]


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
    """The judge, the target, the judged text and the text a fix is checked against, or None for a call no judge
    reads."""
    tool_name = str(event.get("tool_name") or "")
    tool_input = event.get("tool_input") or {}
    is_edit = event.get("hook_event_name") == "PostToolUse"
    if is_edit and Path(str(tool_input.get("file_path") or "")).suffix.lower() in JSON_SUFFIXES:
        return judged_json_edit(event)
    if is_edit:
        file_path = str(tool_input.get("file_path") or "")
        suffix, session_folder = Path(file_path).suffix.lower(), Path(event.get("cwd") or os.getcwd()).resolve()
        if suffix not in PROSE_SUFFIXES and (suffix not in CODE_SUFFIXES or is_scratch(file_path, session_folder)):
            return None
        if suffix == ".md" and is_agent_note(Path(file_path)):
            return None
        added_text = str(tool_input.get("new_string") if tool_name == "Edit" else tool_input.get("content") or "")
        try:
            file_text = Path(file_path).read_text(encoding="utf-8")
        except OSError:
            file_text = ""
        # A fix of a hook's name is a new file, so the finding stays open while the agent keeps editing the old file.
        return (HARNESS_EDIT_JUDGE if is_harness_file(file_path) else EDIT_JUDGE, file_path,
                f"{new_hook_name(event)}\n{added_text}", f"{agent_hook_name(file_path)}\n{file_text}")
    if tool_name == "Bash":
        command = str(tool_input.get("command") or "")
        publishing = PUBLISHING_COMMAND.search(command)
        if not publishing:
            return None
        return PUBLISH_JUDGE, " ".join(publishing.group(1).split()), command, command
    if tool_name.startswith("mcp__"):
        prose_fields = PROSE_FIELDS | {"name"} if tool_name.endswith(ENTITIES_WITH_NAMES) else PROSE_FIELDS
        published_text = "\n\n".join(published_prose(tool_input, prose_fields))
        return (PUBLISH_JUDGE, tool_name, published_text, published_text) if published_text else None
    return None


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


def call_seen_by_judge(event: dict, judged_text: str) -> dict:
    """The part of the tool call the judge reads."""
    tool_name = str(event.get("tool_name") or "")
    tool_input = {"text": judged_text} if tool_name.startswith("mcp__") else event.get("tool_input")
    hook_name = new_hook_name(event)
    return {**({"new_hook_name": hook_name} if hook_name else {}), "tool_name": tool_name, "tool_input": tool_input}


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


def likeness(text: str, refused_text: str) -> float:
    """The share of words the two texts have in common, in the same order: two texts on different subjects share many
    common words, in another order."""
    words, refused_words = (re.findall(r"\w+", each.casefold()) for each in (text, refused_text))
    return SequenceMatcher(None, refused_words, words, autojunk=False).ratio()


def earlier_block(blocks: list[dict], event: dict, text: str) -> dict | None:
    """The block this call answers, among the `blocks` of its file or tool: a file has one, a tool one for each text it
    refused."""
    if event.get("hook_event_name") == "PostToolUse":
        return blocks[0] if blocks else None
    closest = max(blocks, key=lambda block: likeness(text, block["text"]), default=None)
    return closest if closest and likeness(text, closest["text"]) >= MIN_LIKENESS else None


def open_violations(event: dict, state: dict) -> tuple[str, list[dict]] | None:
    """The target and the violations to send back for it, or None when the text passes. Updates `state`."""
    call = judged_call(event)
    if not call:
        return None
    judge, target, judged_text, checked_text = call
    blocks = state.setdefault("blocks_by_target", {}).setdefault(target, [])
    record = earlier_block(blocks, event, judged_text) or {"violations": [], "n_of_blocks": 0}
    if record["violations"]:
        record["violations"] = still_open(record["violations"], checked_text)
    elif record["n_of_blocks"] < MAX_BLOCKS_PER_TARGET:
        record["violations"] = judged_violations(judge, call_seen_by_judge(event, judged_text), judged_text)
    if not record["violations"]:
        return None
    if record["n_of_blocks"] >= MAX_BLOCKS_PER_TARGET:
        log_unresolved(event, target, record["violations"])
        record["violations"] = []
        return None
    record["n_of_blocks"] += 1
    if record["n_of_blocks"] == 1:
        blocks.append(record)
    if event.get("hook_event_name") == "PreToolUse":
        record["text"] = judged_text
    return target, record["violations"]


def hook_output(event: dict, target: str, violations: list[dict]) -> dict:
    if event.get("hook_event_name") == "PostToolUse":
        return {"decision": "block", "reason": EDIT_REASON.format(target=target, violations=listed(violations))}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": PUBLISH_REASON.format(violations=listed(violations))}}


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
        print(json.dumps(hook_output(event, *found), ensure_ascii=False))


if __name__ == "__main__":
    main()
