"""The user's words and the agent's work in a turn, read from Claude Code's transcript, for the hooks that check them.

A transcript is one JSON entry per line. The user's typed words are the `user` entries that are not tool results, meta
notes or compaction summaries, plus the messages queued while the turn ran; pasted blocks, reminders and attachments
inside them are not the user's own words (`NOT_TYPED`). A subagent's calls are in a transcript of its own, in a folder
beside the session's (`session_transcripts`).
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from repository import checkout

FENCE = re.compile(r"^```.*?^```[ \t]*$", re.M | re.S)
# Text that reached the prompt without being the user's own words: pasted blocks, reminders, attachments.
NOT_TYPED = re.compile(r"<(pasted_content|system-reminder|attachment)\b[^>]*>.*?</\1\b[^>]*>", re.S)

WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
WRITE_MCP = re.compile(r"^mcp__.*__(bulk_?)?(save|create|update|upsert|delete|edit|write|post|publish|submit|upload|send|merge)", re.I)
WRITE_SHELL = re.compile(
    r"\bgit\s+(commit|push|merge|rebase|reset|checkout|switch)\b|\bsed\s+-i|\b(rm|mv|cp|tee|mkdir|touch)\s"
    r"|>>?\s*(?!/dev/null)[\w./~$\"']|\bopen\([^()\n]*,\s*[\"'][wax]|\.write_(text|bytes)\("
)
# Git commands that change working-tree files without naming them. A branch opened on the current commit changes none.
TREE_REWRITE = re.compile(
    r"\bgit\s+(?!(checkout|switch)(\s+-q)?\s+(-[bc]|--create)\s+[^\s;&|]+[ \t]*([;&|\n]|$))"
    r"(checkout|switch|merge|rebase|reset|pull|stash|apply|am|cherry-pick|revert|restore)\b")
# The words of a shell command, its quoted strings whole, and the start of a path that only the shell can resolve.
SHELL_WORD = re.compile(r"""[^\s'"`=;|&<>(),:]+""")
QUOTED = re.compile(r"""(["'])([^"'\n]+)\1""")
UNRESOLVED = re.compile(r"^(?:\.{1,2}/|\$\{?\w+\}?/)+")


class WritingCall(NamedTuple):
    """A tool call that writes `files`, or a shell command that leaves no record of them."""
    at: float
    files: tuple[str, ...]
    command: str
    folder: str


def queued_prompt(entry: dict) -> str | None:
    """The words of a message the user typed while the turn ran, which the transcript stores as an attachment."""
    attachment = entry.get("attachment") if entry.get("type") == "attachment" else None
    if not isinstance(attachment, dict) or attachment.get("type") != "queued_command":
        return None
    if attachment.get("commandMode", "prompt") != "prompt":
        return None
    if (attachment.get("origin") or {}).get("kind", "human") != "human":
        return None
    prompt = attachment.get("prompt")
    return prompt if isinstance(prompt, str) and prompt.strip() else None


def typed_text(content) -> str | None:
    """The words the user typed in a transcript `user` entry, or None for tool results and injected messages."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list) or any(block.get("type") == "tool_result" for block in content):
        return None
    texts = [block.get("text", "") for block in content if block.get("type") == "text"]
    return "\n".join(texts) if texts else None


def is_writing_tool(tool_use: dict) -> bool:
    name = tool_use.get("name", "")
    tool_input = tool_use.get("input") or {}
    if name in WRITE_TOOLS or WRITE_MCP.match(name):
        return True
    if name == "Bash":
        return bool(WRITE_SHELL.search(str(tool_input.get("command", ""))))
    return False


def is_typed_entry(entry: dict) -> bool:
    """Whether a transcript entry is a message the user typed. Claude Code also writes as user entries the meta notes,
    the compaction summary, the notification of a finished background task or scheduled task, and a plugin command;
    an entry with an `origin` is typed only when its kind is `human`, and an older entry without one only when it is
    no task notification."""
    if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary")
            or entry.get("isVisibleInTranscriptOnly")):
        return False
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind"):
        return origin["kind"] == "human"
    content = (entry.get("message") or {}).get("content")
    return not (isinstance(content, str) and content.lstrip().startswith("<task-notification>"))


def turn_id(path: str | None) -> str | None:
    """The id of the message the user typed to open the current turn, or None without a readable transcript. Hooks
    that keep state per turn key it on this id: `stop_hook_active` and Claude Code's own block count reset at every
    tool call, the id only at the user's next message."""
    try:
        with open(path or "", encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return None
    for n_of_entry in range(len(entries) - 1, -1, -1):
        entry = entries[n_of_entry]
        typed = typed_text((entry.get("message") or {}).get("content")) if is_typed_entry(entry) else None
        if typed and typed.strip():
            return str(entry.get("uuid") or entry.get("promptId") or n_of_entry)
    return None


def read_turn(path: str | None) -> tuple[str, str, bool]:
    """From the transcript: the user's words this turn, the final text after the last tool call, and whether the turn
    wrote. The words are the prompt that opened the turn followed by each message the user sent while it ran."""
    if not path:
        return "", "", False
    try:
        with open(path, encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return "", "", False
    prompt, mid_turn_prompts, final_parts, has_written, is_final_text = "", [], [], False, True
    failed_ids = {block.get("tool_use_id") for entry in entries
                  for block in ((entry.get("message") or {}).get("content") or [])
                  if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error")}
    for entry in reversed(entries):
        content = (entry.get("message") or {}).get("content")
        mid_turn_prompt = queued_prompt(entry)
        if mid_turn_prompt:
            mid_turn_prompts.append(mid_turn_prompt)
            continue
        if is_typed_entry(entry):
            typed = typed_text(content)
            if typed is not None and typed.strip():
                prompt = typed
                break
            continue
        if entry.get("type") != "assistant" or not isinstance(content, list):
            continue
        tool_uses = [block for block in content if block.get("type") == "tool_use"]
        if tool_uses:
            is_final_text = False
            has_written = has_written or any(is_writing_tool(tool_use) and tool_use.get("id") not in failed_ids
                                             for tool_use in tool_uses)
        elif is_final_text:
            final_parts.extend(block.get("text", "") for block in reversed(content) if block.get("type") == "text")
    user_words = "\n\n".join([prompt, *reversed(mid_turn_prompts)]).strip()
    return user_words, "\n\n".join(reversed(final_parts)), has_written


def session_transcripts(path: str | None) -> list[Path]:
    """The session's transcript, then the ones of its subagents, nested folders included."""
    if not path:
        return []
    main = Path(path).expanduser()
    return [main, *sorted((main.with_suffix("") / "subagents").rglob("*.jsonl"))]


def written_at(entry: dict) -> float:
    """When Claude Code wrote the transcript entry, in seconds since the epoch; 0 when the entry doesn't say."""
    try:
        return datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def changed_files(entry: dict) -> tuple[str, ...]:
    """The files Claude Code saw change while the shell command of a tool result ran: the ones the command wrote, and
    now and then one another session saved meanwhile. Empty when it recorded none, as in every subagent's transcript."""
    details = entry.get("toolUseResult")
    diff = details.get("bashEditDiff") if isinstance(details, dict) else None
    files = diff.get("changedFiles") if isinstance(diff, dict) else None
    return tuple(map(str, files)) if isinstance(files, list) else ()


def writing_calls(transcript_path: str | None) -> list[WritingCall] | None:
    """The calls of the session and its subagents that write files, or None without a readable transcript."""
    call_by_id, is_readable = {}, False
    for transcript in session_transcripts(transcript_path):
        try:
            lines = transcript.read_bytes().split(b"\n")
        except OSError:
            continue
        for line in filter(None, lines):
            is_readable = True
            if b'"tool_use"' not in line and b'"changedFiles"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("type") not in ("assistant", "user"):  # The record of a request repeats earlier calls.
                continue
            for block in (entry.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and (block.get("name") == "Bash" or is_writing_tool(block)):
                    tool_input = block.get("input") or {}
                    file = tool_input.get("file_path") or tool_input.get("notebook_path")
                    call_by_id[block.get("id") or len(call_by_id)] = WritingCall(
                        written_at(entry), (str(file),) if file else (), str(tool_input.get("command") or ""),
                        str(entry.get("cwd") or ""))
                elif block.get("tool_use_id") in call_by_id:
                    call = call_by_id[block["tool_use_id"]]
                    if not call.files and not TREE_REWRITE.search(call.command):
                        call_by_id[block["tool_use_id"]] = call._replace(files=changed_files(entry))
    calls = [call for call in call_by_id.values() if call.files or WRITE_SHELL.search(call.command)]
    return calls if is_readable else None


def named_files(command: str) -> set[str]:
    """Each word of a shell command that may name a file, without the folders only the shell can resolve."""
    joined = re.sub(r"""["'](?=/)|(?<=/)["']""", "", command)  # `"$ROOT"/app.py` is one word.
    words = {UNRESOLVED.sub("", os.path.expanduser(word))
             for word in SHELL_WORD.findall(joined) + [quoted for _, quoted in QUOTED.findall(command)]}
    return {os.path.realpath(word) if os.path.isabs(word) else word for word in words}


def last_change(file: Path) -> float:
    """When the file was last written, renamed or replaced; infinity for a deleted one, which keeps no time."""
    try:
        return file.lstat().st_ctime
    except OSError:
        return math.inf


def written_by_session(root: Path, calls: list[WritingCall] | None, paths: list[str],
                       counts_doubts: bool = True) -> dict[str, float]:
    """The `paths` of the checkout at `root` that the session's `calls` wrote, each with the time of its last write: the
    files of a call, or without a record of them the ones a writing shell command names by path or file name. A file
    unchanged since a command began was only read by it. Another session working in the same checkout, or the user, writes
    the rest.

    With `counts_doubts` the paths nobody can place count too, at time 0: every path without a readable transcript, and
    every path once a git command rewrote the working tree."""
    if calls is None:
        return dict.fromkeys(paths, 0.0) if counts_doubts else {}
    times_by_name = {}
    for call in calls:
        is_here = not call.folder or checkout(call.folder) == root or str(root) in call.command
        if counts_doubts and is_here and TREE_REWRITE.search(call.command):
            return dict.fromkeys(paths, 0.0)
        for name in [os.path.realpath(root / file) for file in call.files] or named_files(call.command):
            if is_here or os.path.isabs(name):
                times_by_name.setdefault(name, []).append(call.at)
    time_by_path = {}
    for path in paths:
        changed_at = last_change(root / path)
        parts = (root / path).resolve().parts
        names = {str(Path(*parts)), *("/".join(parts[start:]) for start in range(1, len(parts)))}
        times = [moment for name in names for moment in times_by_name.get(name, []) if moment <= changed_at]
        if times:
            time_by_path[path] = max(times)
    return time_by_path
