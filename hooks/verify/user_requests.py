"""The requests the user typed in a session, read from its transcript, newest first.

The verifier gets the latest ones whole, and the model that may skip it gets the user's own words in them, shortened.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from transcript import NOT_TYPED, is_typed_entry, queued_prompt, typed_text  # noqa: E402

N_OF_REQUESTS = 3
MAX_MESSAGES_CHARS = 6000
MAX_MESSAGE_CHARS = 600
# Blocks the app adds to the user's message, entries in the user's name that ask for nothing, and the note before each
# command Claude Code runs itself, such as `/model sonnet`.
ADDED_BLOCK = re.compile(r"<(system-reminder|attachment)\b[^>]*>.*?</\1\b[^>]*>", re.S)
NO_REQUEST = re.compile(r"<(bash|local-command)-|\[Request interrupted by user")
OWN_COMMAND_NOTE = "<local-command-caveat>"


@lru_cache(maxsize=1)
def read_entries(path: str | None) -> list[dict]:
    if not path:
        return []
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def tagged_text(tag: str, text: str) -> str:
    match = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return match[1].strip() if match else ""


def request_text(entry: dict) -> str:
    """The message the user typed in a transcript entry, with the text they pasted; "" for an entry that asks for
    nothing, like a command with no words after its name."""
    typed = queued_prompt(entry)
    if typed is None and is_typed_entry(entry):
        typed = typed_text((entry.get("message") or {}).get("content"))
    text = ADDED_BLOCK.sub("", typed or "").strip()
    command = tagged_text("command-name", text)
    if command:
        command_words = tagged_text("command-args", text)
        return f"{command} {command_words}" if command_words else ""
    return "" if NO_REQUEST.match(text) else text


def user_requests(transcript_path: str | None) -> Iterator[tuple[str, bool]]:
    """The messages the user typed in the main session, newest first, each with whether it was queued while the agent
    worked. The commands Claude Code runs itself are none of them."""
    entries = read_entries(transcript_path)
    for entry_before, entry in reversed(list(zip([{}, *entries], entries))):
        note = typed_text((entry_before.get("message") or {}).get("content")) or ""
        request = "" if note.startswith(OWN_COMMAND_NOTE) else request_text(entry)
        if request:
            yield request, queued_prompt(entry) is not None


def latest_requests(transcript_path: str | None) -> list[str]:
    """The last `N_OF_REQUESTS` messages that opened a turn, with the ones queued after them, oldest first."""
    requests, n_of_turns = [], 0
    for request, is_queued in user_requests(transcript_path):
        requests.append(request)
        n_of_turns += not is_queued
        if n_of_turns == N_OF_REQUESTS:
            break
    return requests[::-1]


def without_middle(text: str, max_chars: int) -> str:
    """`text` cut to about `max_chars` in its middle: a long message states its request at one of its ends."""
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars // 2].rstrip()} [...] {text[-(max_chars // 2):].lstrip()}"


def judged_messages(transcript_path: str | None) -> list[str]:
    """The user's own words in the latest messages, up to `MAX_MESSAGES_CHARS`, oldest first, long ones shortened."""
    messages, n_of_chars = [], 0
    for request, _ in user_requests(transcript_path):
        message = without_middle(NOT_TYPED.sub("", request).strip(), MAX_MESSAGE_CHARS)
        n_of_chars += len(message)
        if n_of_chars > MAX_MESSAGES_CHARS:
            break
        messages.append(message)
    return list(filter(None, messages[::-1]))
