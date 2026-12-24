#!/usr/bin/env python3
"""Hold the agent to the sources the user gives: open each link, and stop when a source fails to open.

The sources are the links in the words the user typed this turn, and the files and folders those words name that
exist on disk or look like a path (a folder and a suffix) (a word starting with `@` is already attached by Claude Code). A source counts as opened when a tool
call of the turn names it in its input and returns without error, and as failed when no such call succeeded and one
whose only job is to open it (a read, a fetch, an MCP tool, a lone `curl` or `wget`) returned an error. Chosen by `hook_event_name`:

- `PreToolUse` on `Edit|Write|NotebookEdit`: denies the edit while a source failed, so the agent stops before it
  works without the source, unless the edit itself writes the source (a link to insert).
- `Stop`: sends the agent back when a source failed and the final message does not name it, every attempt; and once,
  when a link was never opened: whether the user gave it to consult or as text of the task is a question of meaning,
  so the agent decides it, and sending the same message again ends it. A file merely named and never opened passes: a
  path in a sentence is often context, not a request to read. Code and `>` quotes hold no sources. After the
  agent's answer to the user, a report of another session or a finished background task starts it again: its next
  messages are checked only against the words the user typed meanwhile.

The rules live in `rules.md` beside this script; the agent meets them only through this hook.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shell  # noqa: E402
from transcript import (FENCE, is_typed_entry, opens_turn, origin_kind, own_words, queued_prompt,  # noqa: E402
                        typed_text)

OPENING_TOOLS = {"Read", "WebFetch", "NotebookRead"}
URL = re.compile(r"https?://[^\s<>\"'`)\]]+")
PATH_WORD = re.compile(r"[\w.~@-]*/[\w./~@-]*|[\w-]+\.[A-Za-z]\w{0,5}")
TRAILING = ".,;:!?"
INLINE_CODE = re.compile(r"`[^`\n]+`")
QUOTE = re.compile(r"^[ \t]*>.*", re.M)
EDIT_REASON = ("kulmine: the user gave {sources}, and it failed to open. Stop here: tell the user in chat which "
               "source failed and why, before any work without the source.")
STOP_REASON = "kulmine: {problems}. Then rewrite your last chat message."


def turn(path: str | None, is_end: bool = False) -> tuple[str, list[tuple[dict, bool | None]]]:
    """The words the user typed this turn, and each tool call since, with whether it returned an error (None while
    it has no result yet). With `is_end` it skips the words the agent answered before a report or a finished task
    started it again."""
    if not path:
        return "", []
    try:
        with open(path, encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return "", []
    start, prompts = len(entries), []
    for index in range(len(entries) - 1, -1, -1):
        entry = entries[index]
        mid_turn_prompt = queued_prompt(entry)
        if mid_turn_prompt:
            prompts.append(mid_turn_prompt)
            continue
        if is_typed_entry(entry):
            typed = typed_text((entry.get("message") or {}).get("content"))
            if typed is not None and typed.strip():
                prompts.append(typed)
                start = index
                break
        elif opens_turn(entry) or origin_kind(entry) == "task-notification":
            start = index
        elif is_end and start < len(entries) and entry.get("type") == "assistant":
            break
    calls, errors_by_id = [], {}
    for entry in entries[start + 1:]:
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_use":
                calls.append(block)
            elif block.get("type") == "tool_result":
                errors_by_id[block.get("tool_use_id")] = bool(block.get("is_error"))
    words = "\n\n".join(reversed(prompts))
    return words, [(call, errors_by_id.get(call.get("id"))) for call in calls]


def sources(words: str, cwd: Path) -> tuple[list[str], list[str]]:
    """The links and the files the user's own words name: those on disk, and paths with a folder and a suffix that
    may be missing, so a failed read of them counts."""
    typed = INLINE_CODE.sub(" ", QUOTE.sub(" ", FENCE.sub(" ", own_words(words))))
    links = list(dict.fromkeys(match.rstrip(TRAILING) for match in URL.findall(typed)))
    without_links = URL.sub(" ", typed)
    files = []
    for word in PATH_WORD.findall(without_links):
        word = word.rstrip(TRAILING)
        if word.startswith("@") or word in files:
            continue
        path = Path(word).expanduser()
        if not path.is_absolute():
            path = cwd / path
        if len(word) > 2 and (path.exists() or ("/" in word and path.suffix)):
            files.append(word)
    return links, files


def spellings(source: str, cwd: Path) -> list[str]:
    """The ways a tool call can name the source: as typed, a link without its scheme or trailing slash, a file by its
    absolute path."""
    if URL.fullmatch(source):
        return [re.sub(r"^https?://", "", source).rstrip("/")]
    path = Path(source).expanduser()
    return [source, str(path if path.is_absolute() else Path(os.path.normpath(cwd / path)))]


def opens(call: dict) -> bool:
    """Whether the call's only job is to open what it names: a read, a fetch, an MCP tool, a shell command that is
    one `curl` or `wget`. Any other shell command fails for many reasons (a failing test after a `head`, a `grep`
    with no match, a hook's denial), so its error says nothing about the source."""
    name = str(call.get("name"))
    if name == "Bash":
        commands = shell.invocations(str((call.get("input") or {}).get("command") or ""))
        return len(commands) == 1 and Path(commands[0][0]).name in {"curl", "wget"}
    return name in OPENING_TOOLS or name.startswith("mcp__")


def status(source: str, calls: list[tuple[dict, bool | None]], cwd: Path) -> str:
    """`opened` when a call naming the source succeeded, `failed` when only calls that open it returned errors,
    `untouched` when no call names it."""
    names = spellings(source, cwd)
    naming = [(call, is_error) for call, is_error in calls
              if any(name in json.dumps(call.get("input"), ensure_ascii=False) for name in names)]
    if not naming:
        return "untouched"
    if any(is_error is False for _, is_error in naming):
        return "opened"
    if any(is_error and opens(call) for call, is_error in naming):
        return "failed"
    return "opened"


def pronoun(names: list[str]) -> str:
    return "it" if len(names) == 1 else "them"


def listing(names: list[str]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def check(event: dict) -> dict | None:
    cwd = Path(event.get("cwd") or os.getcwd())
    words, calls = turn(event.get("transcript_path"), is_end=event.get("hook_event_name") == "Stop")
    links, files = sources(words, cwd)
    failed = [source for source in links + files if status(source, calls, cwd) == "failed"]
    if event.get("hook_event_name") == "PreToolUse":
        this_edit = json.dumps(event.get("tool_input"), ensure_ascii=False)
        unused = [source for source in failed if not any(name in this_edit for name in spellings(source, cwd))]
        if not unused:
            return None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": EDIT_REASON.format(sources=listing(unused))}}
    message = str(event.get("last_assistant_message") or "")
    unnamed = [source for source in failed
               if not any(name in message for name in (source, Path(source).name) if name)]
    unopened = [] if event.get("stop_hook_active") else [
        link for link in links if status(link, calls, cwd) == "untouched"]
    problems, faults = [], []
    if unnamed:
        problems.append(f"{listing(unnamed)} failed to open: tell the user which source failed and why")
        faults.append(f"the reply leaves out that {listing(unnamed)} failed to open")
    if unopened:
        faults.append(f"the agent never opened {listing(unopened)}")
        problems.append(f"the user gave {listing(unopened)} and you never opened {pronoun(unopened)}: if the user gave "
                        f"{pronoun(unopened)} to consult, open {pronoun(unopened)} and use {pronoun(unopened)}; if "
                        f"{pronoun(unopened)} {'is' if len(unopened) == 1 else 'are'} only text of the task (a link to "
                        f"insert, an address to set, an example), send the same message again")
    if not problems:
        return None
    return {"decision": "block", "reason": STOP_REASON.format(problems="; ".join(problems)), "fault": ", ".join(faults)}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict):
        return
    decision = check(event)
    if decision:
        print(json.dumps(decision, ensure_ascii=False))


if __name__ == "__main__":
    main()
