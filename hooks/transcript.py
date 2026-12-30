"""The user's words and the agent's tool calls, read from Claude Code's transcript.

A transcript is one JSON entry per line. The user's typed words are the `user` entries that are not tool results, meta
notes or compaction summaries, plus the messages queued while the turn ran; pasted blocks, reminders and attachments
inside them are not the user's own words (`own_words`). A subagent's calls are in a transcript of its own, in a folder
beside the session's (`session_transcripts`).
"""

from __future__ import annotations

import json
import os
import re
from contextlib import suppress
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import Iterator

from repository import checkouts_of, is_scratch
from shell import WRITE_WORDS, writes_files

# A block of code. A list item indents the block, or opens it on the marker's own line.
FENCE = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(`{3,}|~{3,})[^`\n]*$.*?^[ \t]*\1[ \t]*$", re.M | re.S)
# Claude Code, its app and other sessions add blocks to the user's words: pasted text, a reminder, a command and its
# output, an element picked on a page, the lines selected in an editor, a report. Each stands on lines of its own, in a
# tag named here or in one with a hyphen in its name. `command-name` and `command-args` hold a slash command the user
# typed.
ADDED_TAG = re.compile(r"(?:^|(?<=>))[ \t]*<(attachment|pasted_content|ide_[a-z_]+"
                       r"|(?!command-(?:name|args)\b)[a-z]+(?:-[a-z]+)+)\b([^<>]*)>", re.M)
PASTE_ID = re.compile(r" id=[^\s<>]+")
END_OF_BLOCK = re.compile(r"[ \t]*(?=<|$)", re.M)

WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}


class Call:
    """A tool call that can write files, when it has a `file` or a `command`."""

    def __init__(self, entry: dict, tool_use: dict) -> None:
        name, tool_input = str(tool_use.get("name")), tool_use["input"]
        self.start = seconds(entry.get("timestamp"))
        self.end: float | None = None  # The time of its result.
        self.folder = str(entry.get("cwd") or os.getcwd())
        self.file = self.command = ""
        if name in WRITE_TOOLS:
            self.file = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        elif name == "Bash" or name.startswith("mcp__"):
            words = tool_input.get("command") if name == "Bash" else "\n".join(map(str, tool_input.values()))
            self.command = str(words or "").replace("\\", "")
        self.shell_command = str(words or "") if name == "Bash" else ""

    @cached_property
    def is_writing(self) -> bool:
        """Whether it can write a file the session keeps. The input of an MCP tool may be code or prose, so a word that
        writes is enough there."""
        if self.file:
            return not is_scratch(os.path.join(self.folder, self.file), Path(self.folder).resolve())
        if self.shell_command:
            return writes_files(self.shell_command, self.folder)
        return bool(WRITE_WORDS.search(self.command))


    @cached_property
    def checkouts(self) -> set[Path]:
        """The checkouts it can write in."""
        return checkouts_of("", os.path.dirname(self.file)) if self.file else checkouts_of(self.command, self.folder)


def queued_prompt(entry: dict) -> str | None:
    """The words of a message the user typed while the turn ran, which the transcript stores as an attachment."""
    attachment = entry.get("attachment") if entry.get("type") == "attachment" else None
    if not isinstance(attachment, dict) or attachment.get("type") != "queued_command":
        return None
    if attachment.get("commandMode", "prompt") != "prompt":
        return None
    if (attachment.get("origin") or {}).get("kind", "human") != "human":
        return None
    prompt = typed_text(attachment.get("prompt")) or ""
    return prompt if prompt.strip() else None


def own_words(text: str, opening_tag: re.Pattern = ADDED_TAG) -> str:
    """The words the user typed in `text`, without the blocks added to them: the ones an `opening_tag` starts."""
    kept, end, missing = [], 0, set()
    for tag in opening_tag.finditer(text):
        name, attributes = tag.groups()
        # Pasted text may hold any tag: its closing tag repeats the id of the opening one, alone.
        paste_id = PASTE_ID.search(attributes) if name == "pasted_content" else None
        closing_tag = f"</{name}{paste_id[0] if paste_id else ''}>"
        if tag.start() < end or closing_tag in missing:
            continue
        closed_at = text.find(closing_tag, tag.end())
        if closed_at < 0:
            missing.add(closing_tag)
        elif END_OF_BLOCK.match(text, closed_at + len(closing_tag)):
            kept.append(text[end:tag.start()])
            end = closed_at + len(closing_tag)
    return "".join([*kept, text[end:]])


def typed_text(content) -> str | None:
    """The words the user typed in the content of a message, or None for tool results and injected messages."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list) or any(block.get("type") == "tool_result" for block in content):
        return None
    texts = [block.get("text", "") for block in content if block.get("type") == "text"]
    return "\n".join(texts) if texts else None


def origin_kind(entry: dict) -> str | None:
    """Who sent a transcript entry, as Claude Code names it: `human`, `task-notification`, `plugin` and others."""
    origin = entry.get("origin")
    return origin.get("kind") if isinstance(origin, dict) else None


def opens_turn(entry: dict) -> bool:
    """Whether the agent starts a turn at this transcript entry: at a message the user typed, or at a report of another
    session or of the app. The other user entries continue a turn: the meta notes, the compaction summary, and those of
    another origin, like the notification of a finished background task, which older versions leave without an origin."""
    if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary")
            or entry.get("isVisibleInTranscriptOnly") or origin_kind(entry) not in (None, "human")):
        return False
    text = (typed_text((entry.get("message") or {}).get("content")) or "").strip()
    return bool(text) and not text.startswith("<task-notification>")


def is_typed_entry(entry: dict) -> bool:
    """Whether a transcript entry is a message the user typed: a report opens a turn too, with no origin and no words
    outside its blocks."""
    return opens_turn(entry) and (origin_kind(entry) == "human"
                                  or bool(own_words(typed_text(entry["message"]["content"])).strip()))


def entries_of(path: str | None) -> list[dict]:
    """Every entry of a transcript, none when it cannot be read."""
    try:
        with open(path or "", encoding="utf-8") as transcript:
            return [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return []


def typed_words(entries: list[dict], since_answer: bool = False) -> tuple[str, int]:
    """The last words the user typed, the messages sent while the agent worked included, and the index of the entry its
    work on them starts at. With `since_answer` they are the ones the agent has not answered: after its answer, a report
    of another session or a finished background task starts it again."""
    start, prompts = len(entries), []
    for index in range(len(entries) - 1, -1, -1):
        entry = entries[index]
        if mid_turn_prompt := queued_prompt(entry):
            prompts.append(mid_turn_prompt)
        elif is_typed_entry(entry):
            prompts.append(typed_text(entry["message"]["content"]))
            start = index
            break
        elif opens_turn(entry) or origin_kind(entry) == "task-notification":
            start = index
        elif since_answer and start < len(entries) and entry.get("type") == "assistant":
            break
    return "\n\n".join(reversed(prompts)), start


def shortened(line: str, max_chars: int = 200) -> str:
    """`line` cut at the last whole word within `max_chars`, with an ellipsis when cut."""
    return line if len(line) <= max_chars else line[:max_chars].rsplit(" ", 1)[0] + "…"


def session_transcripts(path: str | None) -> list[Path]:
    """The session's transcript, then the ones of its subagents, nested folders included."""
    if not path:
        return []
    main = Path(path).expanduser()
    return [main, *sorted((main.with_suffix("") / "subagents").rglob("*.jsonl"))]


def seconds(timestamp: object) -> float:
    """The time a transcript entry gives, in seconds since the epoch, or 0 for none."""
    try:
        return datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def lines_of(transcript: Path) -> Iterator[bytes]:
    """The lines of a transcript, none when it cannot be read. A session's transcripts can fill gigabytes, so memory holds
    one line at a time."""
    # A line can hold megabytes, but the default buffer reads only a few kilobytes at a time.
    with suppress(OSError), transcript.open("rb", buffering=1 << 20) as lines:
        yield from lines


def parsed(line: bytes) -> dict:
    """The entry on a line of the transcript, or an empty one when the line is broken."""
    try:
        entry = json.loads(line)
    except ValueError:
        return {}
    return entry if isinstance(entry, dict) else {}


def calls_in(entry: dict) -> list[dict]:
    """The tool calls of an `assistant` entry. The record of a request repeats earlier ones."""
    message = entry.get("message") if entry.get("type") == "assistant" else None
    blocks = message.get("content") if isinstance(message, dict) else None
    return [block for block in blocks if isinstance(block, dict) and isinstance(block.get("input"), dict)
            ] if isinstance(blocks, list) else []


def entries_with(transcript: Path, needles: set[str]) -> Iterator[dict]:
    """The entries of the transcript that hold one of `needles`."""
    try:
        text = transcript.read_bytes()
    except OSError:
        return
    for needle in needles:
        encoded, position = json.dumps(needle, ensure_ascii=False)[1:-1].encode(), 0
        while (position := text.find(encoded, position)) >= 0:
            start, end = text.rfind(b"\n", 0, position) + 1, text.find(b"\n", position)
            position = end if end >= 0 else len(text)
            yield parsed(text[start:position])
