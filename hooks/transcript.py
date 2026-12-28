"""The user's words and the agent's work in a turn, read from Claude Code's transcript, for the hooks that check them.

A transcript is one JSON entry per line. The user's typed words are the `user` entries that are not tool results, meta
notes or compaction summaries, plus the messages queued while the turn ran; pasted blocks, reminders and attachments
inside them are not the user's own words (`own_words`). A subagent's calls are in a transcript of its own, in a folder
beside the session's (`session_transcripts`).
"""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from bisect import bisect_left
from collections import defaultdict
from contextlib import suppress
from datetime import datetime
from functools import cached_property
from itertools import takewhile
from pathlib import Path
from typing import Iterator, NamedTuple

from repository import GIT, checkouts_of, folders_of, git, git_folder, is_scratch
from shell import WRITE_WORDS, only_reads, writes_files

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
WRITE_MCP = re.compile(r"^mcp__.*__(bulk_?)?(save|create|update|upsert|delete|edit|write|post|publish|submit|upload|send|merge)", re.I)
# Git commands that put back the uncommitted changes they found, the user's among them.
GIVES_BACK = re.compile(GIT + r"(pull|rebase|stash)\b")
# A command that moves the HEAD of a checkout, and the reflog's name for a move that writes files.
MOVES_HEAD = re.compile(GIT + r"(merge|pull|checkout|switch|reset|rebase|cherry-pick|revert|am|commit|stash)\b"
                        r"|\bgh\s+(pr\s+(checkout|merge)|repo\s+sync)\b")
HEAD_MOVE = re.compile(r"(?P<old>\w+) (?P<new>\w+) .*> (?P<second>\d+) [+-]\d+\t"
                       r"(merge|pull|checkout|reset|rebase|cherry-pick|revert|am|commit \((merge|cherry-pick)\))\b")
# The record of the texts the user approves and comments on. `hooks/context/deny_approval_writes.py` keeps the agent off it.
APPROVALS = ".kulmine/approvals.json"
SCRIPT_NAME = re.compile(r"[\w.-]+\.(?:py|sh|[cm]?js|ts|rb|pl)\b")

# The marks of a call that starts or ends, found without parsing its line: the line of a result can hold megabytes.
CALL_ID = re.compile(rb'"(?:tool_use_id|toolUseId)":\s*"([^"]+)"')
TIMESTAMP = re.compile(rb'"timestamp":\s*"([^"]+)"')
IS_ERROR = re.compile(rb'"is_error":\s*true')
IS_DENIED = re.compile(rb'"permissionDecision":\s*\{"decision":\s*"reject"')
# The files Claude Code gives the agent to read: the ones the user attached, the project's instructions.
READ_FILES = {"file", "instructions", "nested_memory"}
# The number the Read tool puts before each line of a file.
LINE_NUMBER = re.compile(r"^[ \t]*\d+\t", re.M)
# A character JSON escapes, once or more: a call may print JSON inside JSON.
ESCAPED_CHAR = re.compile(r"\\+(?:u([0-9a-fA-F]{4})|[nrt])")
# The marks that stand for the words a quote leaves out: `…`, `...`, `[...]`, a note in brackets.
LEFT_OUT = re.compile(r"\[[^\]\n]*\]|…|\.{3}")
# The background tasks that always end, and wake the session with their report. A shell command, a monitor or a scheduled
# prompt may go on for ever, like a development server.
AGENT_TASKS = {"subagent", "workflow"}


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
    def only_reads(self) -> bool:
        return bool(self.shell_command) and only_reads(self.shell_command, self.folder)

    @cached_property
    def checkouts(self) -> set[Path]:
        """The checkouts it can write in."""
        return checkouts_of("", os.path.dirname(self.file)) if self.file else checkouts_of(self.command, self.folder)

    @cached_property
    def text(self) -> str:
        """The command and the scripts it runs, as they are now."""
        texts = [self.command]
        for script in {Path(folder, name) for folder in folders_of(self.command, self.folder)
                       for name in SCRIPT_NAME.findall(self.command)}:
            with suppress(OSError):
                texts.append(script.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(texts)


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


def is_writing_tool(entry: dict, tool_use: dict) -> bool:
    """Whether a tool call of the entry changed something: a file the session keeps, or a service through an MCP tool."""
    name = str(tool_use.get("name"))
    if name.startswith("mcp__"):
        return bool(WRITE_MCP.match(name))
    return Call(entry, {**tool_use, "input": tool_use.get("input") or {}}).is_writing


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


def turn_id(path: str | None) -> str | None:
    """The id of the message that opened the current turn, or None without a readable transcript. Hooks that keep state
    per turn key it on this id: `stop_hook_active` and Claude Code's own block count reset at every tool call, the id
    only at the next message."""
    entries = entries_of(path)
    for n_of_entry in range(len(entries) - 1, -1, -1):
        entry = entries[n_of_entry]
        if opens_turn(entry):
            return str(entry.get("uuid") or entry.get("promptId") or n_of_entry)
    return None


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


class Turn(NamedTuple):
    """The user's words in a turn (the prompt that opened it, none when a report did, then each message sent while it
    ran), the text after its last tool call, whether it wrote, and the words the agent has not answered."""
    words: str
    final_text: str
    has_written: bool
    unanswered_words: str


def read_turn(path: str | None) -> Turn:
    """The last turn of a transcript."""
    entries = entries_of(path)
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
        if opens_turn(entry):
            prompt = typed_text(content) if is_typed_entry(entry) else ""
            break
        if entry.get("type") != "assistant" or not isinstance(content, list):
            continue
        tool_uses = [block for block in content if block.get("type") == "tool_use"]
        if tool_uses:
            is_final_text = False
            has_written = has_written or any(is_writing_tool(entry, tool_use) and tool_use.get("id") not in failed_ids
                                             for tool_use in tool_uses)
        elif is_final_text:
            final_parts.extend(block.get("text", "") for block in reversed(content) if block.get("type") == "text")
    user_words = "\n\n".join([prompt, *reversed(mid_turn_prompts)]).strip()
    return Turn(user_words, "\n\n".join(reversed(final_parts)), has_written, typed_words(entries, since_answer=True)[0])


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


def writing_calls(transcript_path: str | None) -> list[Call] | None:
    """The calls of the session and its subagents that can write files, or None without a readable transcript."""
    call_by_id, allowed_at_by_id, is_readable = {}, {}, False
    for transcript in session_transcripts(transcript_path):
        for line in lines_of(transcript):
            is_readable, is_result = True, b'"tool_result"' in line
            if is_result or b'"call-started"' in line:
                found = CALL_ID.search(line)
                call_id = found[1].decode() if found else ""
                call = call_by_id.get(call_id)
                if is_result and (not call or call.end is not None):  # The record of a request repeats earlier results.
                    continue
                timestamp = TIMESTAMP.search(line)
                moment = seconds(timestamp[1].decode()) if timestamp else 0.0
                if not is_result:  # This row may come before the call's own.
                    allowed_at_by_id[call_id] = moment
                elif IS_DENIED.search(line) or (call.file and IS_ERROR.search(line)):
                    del call_by_id[call_id]
                else:
                    call.start, call.end = allowed_at_by_id.get(call_id, call.start), moment
            elif b'"tool_use"' in line:
                entry = parsed(line)
                for tool_use in calls_in(entry):
                    call = Call(entry, tool_use)
                    if call.file or call.command:
                        call_by_id[tool_use.get("id")] = call
    return list(call_by_id.values()) if is_readable else None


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


def texts_in(content: object) -> Iterator[str]:
    """The texts in the content of a message or of an attached file: a string, a block or a list of blocks."""
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for block in content:
            yield from texts_in(block)
    elif isinstance(content, dict):
        for field in ("text", "content", "file", "files"):
            yield from texts_in(content.get(field))


def read_texts(entry: dict) -> Iterator[str]:
    """The texts an entry gave the agent to read: a message of the user, a file (`READ_FILES`), the result of a call.
    The agent's own words stay out: a result's entry repeats the call's input in `toolUseResult`, and the notes of a hook
    or a compaction may repeat a reply."""
    attachment = entry.get("attachment")
    if typed_prompt := queued_prompt(entry):
        yield typed_prompt
    elif entry.get("type") == "attachment" and isinstance(attachment, dict) and attachment.get("type") in READ_FILES:
        yield from texts_in(attachment)
    elif entry.get("type") == "user" and not (entry.get("isMeta") or entry.get("isCompactSummary")):
        yield from texts_in((entry.get("message") or {}).get("content"))


def words_of(text: str) -> str:
    """The words of the text alone, in lower case, one space apart: a quote may change the punctuation around them, like
    an apostrophe or a word in bold. The marks of the place the text was read in go too: line numbers, the escapes of
    JSON."""
    plain = ESCAPED_CHAR.sub(lambda char: chr(int(char[1], 16)) if char[1] else " ", LINE_NUMBER.sub("", text))
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", plain).casefold()))


def was_read(path: str | None, words: str) -> bool:
    """Whether the agent read `words` in the session (`read_texts`), on one line or on several."""
    # Every transcript writes plain letters and digits as they are. A quote may change the capital it opens with.
    after_capital = re.sub(r"^\W*\w", "", words)
    runs = re.findall(r"[A-Za-z0-9]+", after_capital) or re.findall(r"\w+", after_capital) or [words]
    quoted_words = words_of(words)
    return bool(path) and any(
        quoted_words in words_of(text) for entry in entries_with(Path(path), {max(runs, key=len)})
        for text in read_texts(entry) if all(run in text for run in runs))


def is_quote(quote: str, prompt: str, path: str | None) -> bool:
    """Whether the words of `quote` stand in the user's `prompt` or in a text the agent read in the session, each part
    between two marks of `LEFT_OUT` by itself."""
    typed = words_of(prompt)
    return all(words_of(part) in typed or was_read(path, part) for part in LEFT_OUT.split(quote))


def change_times(file: Path) -> tuple[float, float]:
    """The times of the file's last write, and of its last write or move. A deleted file has those of the nearest folder
    left, and a submodule those of its reflog, since a new commit there changes it."""
    if (file / ".git").exists():
        file = git_folder(file) / "logs" / "HEAD"
    while not os.path.lexists(file):
        file = file.parent
    status = file.lstat()
    return status.st_mtime, status.st_ctime


def deleted_folders(file: Path) -> Iterator[Path]:
    """The folders deleted around the file."""
    return takewhile(lambda folder: not folder.exists(), file.parents)


def is_named(names: list[str], command: str) -> bool:
    return any(name in command and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", command) for name in names)


def brought_by_others(root: Path, calls: list[Call], paths: list[str], since: float) -> set[str]:
    """The `paths` of the checkout as a git command of somebody else left them `since` a moment: a merge the user ran in a
    terminal, for one. The reflog holds each move of HEAD, and no call of the session made these. The last move that
    changed a file decides."""
    try:
        reflog = (git_folder(root) / "logs" / "HEAD").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()

    def changed(*commits: str) -> set[str]:
        return set((git(root, "diff", "--name-only", "--no-renames", "-z", *commits) or "").split("\0"))

    brought, undecided = set(), set(paths)
    for move in filter(None, map(HEAD_MOVE.match, reversed(reflog.splitlines()))):
        second = int(move["second"])
        if second < int(since) or not undecided:
            break
        moved_paths = undecided & changed(move["old"], move["new"])
        undecided -= moved_paths
        if moved_paths and not any(int(call.start) <= second <= (math.inf if call.end is None else call.end)
                                   and MOVES_HEAD.search(call.text) for call in calls):
            brought |= moved_paths - changed(move["new"])  # Without the files changed since the move.
    return brought


def written_by_session(root: Path, calls: list[Call] | None, paths: list[str],
                       counts_doubts: bool = True) -> dict[str, float]:
    """The `paths` of the checkout at `root` that the session's `calls` wrote, each with the time of its last write. The
    user, or another session at work in the same checkout, wrote the rest.

    An edit tool writes the file it is given. A shell command, or an MCP tool, wrote a file that changed while it ran, if
    it writes files (`Call.is_writing`) or holds the file's name, or runs a script that holds the name. The next change in
    the folder hides the time of a deletion, so the name alone tells the command that deleted a file, or a folder around
    it. The writes of a background command go unseen, and so do those of a program that gives no name.

    The user's own work stays out, though it falls in the time of a command or an earlier call named the file: the record
    of the texts they approve (`APPROVALS`), and the files their git commands bring in (`brought_by_others`).

    With `counts_doubts` the name alone is enough for every file, a git command wrote the changes it put back, and a
    command without a result wrote each file that changed since it began. Without a readable transcript every path
    counts."""
    if calls is None or not paths:  # A long session has thousands of calls and tens of checkouts.
        return dict.fromkeys(paths, 0.0) if counts_doubts else {}
    paths = [path for path in paths if path != APPROVALS]
    times_by_path = {path: change_times(root / path) for path in paths}
    names_by_path = {path: [Path(path).name, *(folder.name for folder in deleted_folders(root / path))] for path in paths}
    changes = sorted((moment, path) for path, times in times_by_path.items() for moment in times)
    known_by_name = [path for path in paths if counts_doubts or not os.path.lexists(root / path)]
    moments_by_path, brought = defaultdict(list), None
    # Some disks cut a file's time to the second, and Claude Code cuts the times of the transcript to the millisecond.
    has_fractions = any(moment % 1 for moment, _ in changes)
    for call in calls:
        start, ended_at = call.start if has_fractions else int(call.start), call.start if call.end is None else call.end
        end = math.inf if call.end is None and counts_doubts else ended_at + 0.001
        meanwhile = changes[bisect_left(changes, (start,)):bisect_left(changes, (end,))]
        if call.file:
            path = os.path.relpath(os.path.realpath(call.file), root)
            if path in times_by_path and start <= max(times_by_path[path]):
                moments_by_path[path] += [moment for moment, changed in meanwhile if changed == path] or [ended_at]
            continue
        is_sure = call.is_writing and (counts_doubts or not GIVES_BACK.search(call.command))
        if call.only_reads:
            continue
        writes = [(moment, path) for moment, path in meanwhile if is_sure or is_named(names_by_path[path], call.text)]
        if call.is_writing:
            writes += [(ended_at, path) for path in known_by_name
                       if start <= max(times_by_path[path]) and is_named(names_by_path[path], call.command)]
        if writes and brought is None:
            # The time of a deletion is unknown, so a merge that deleted a file may be older than every change.
            has_deletions = any(not os.path.lexists(root / path) for path in paths)
            first_moment = min(call.start for call in calls) if has_deletions else changes[0][0]
            brought = brought_by_others(root, calls, paths, since=first_moment)
        for moment, path in writes:
            # `root / path` is a submodule.
            if path not in brought and (root in call.checkouts or root / path in call.checkouts):
                moments_by_path[path].append(moment)
    return {path: max(moments) for path, moments in moments_by_path.items()}
