#!/usr/bin/env python3
"""Print the messages the user typed in the project's Claude Code sessions, oldest first, each after the agent's words it
answers. Maintenance looks for the user's repeated corrections in them.

    user_messages.py [--since YYYY-MM-DD] [--root DIR]

Without `--since` it starts at the commit the last run checked (`refs/kulmine/maintenance`), or MAX_DAYS days ago when
that commit is older or missing. A message counts when the user sent it from the project's folder or from one of its
worktrees. The messages of another repository inside the project's folder stay out: its owner may be somebody else.

The transcripts' format is internal to Claude Code and changes between versions, so the script skips each unreadable
entry.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

HOOKS = Path(__file__).resolve().parents[3] / "hooks"
sys.path[:0] = [str(HOOKS), str(HOOKS / "git")]
from blame import PROJECTS, request_text  # noqa: E402
from repository import checkout, common_folder, git, main_checkout  # noqa: E402
from transcript import is_typed_entry, parsed, queued_prompt, seconds, shortened, typed_text  # noqa: E402

MAX_DAYS = 30
MAX_REPLY_CHARS = 300
AGENT_ENTRY = re.compile(rb'"type":\s*"assistant"')
USER_ENTRY = re.compile(rb'"user"|"queued_command"')


class Message(NamedTuple):
    sent_at: float
    session: str
    reply: str  # The agent's words before the message, "" at the start of a session.
    words: str


def project_checkouts(root: Path) -> set[Path]:
    """The project's folder and its worktrees. A deleted worktree still counts when it was inside the project's folder."""
    listing = git(root, "worktree", "list", "--porcelain") or ""
    checkouts = {root, *map(Path, re.findall(r"^worktree (.+)$", listing, re.M))}
    return checkouts | {Path(os.path.realpath(checkout)) for checkout in checkouts}


def is_in_repository(folder: Path, root: Path) -> bool:
    """Whether a folder belongs to the repository at `root` or to one of its submodules. A deleted folder belongs where its
    nearest parent does."""
    existing_folder = next(parent for parent in (folder, *folder.parents) if parent.is_dir())
    folder_checkout = checkout(str(existing_folder))
    return folder_checkout is not None and common_folder(folder_checkout).is_relative_to(common_folder(root))


def last_check(root: Path) -> float:
    """The time of the commit the last run checked, or MAX_DAYS days ago when that commit is older or missing."""
    commit_time = git(root, "log", "-1", "--format=%ct", "refs/kulmine/maintenance", "--") or "0"
    return max(float(commit_time), time.time() - MAX_DAYS * 24 * 3600)


def reply_words(agent_line: bytes) -> str:
    """The agent's words on a line of the transcript."""
    blocks = (parsed(agent_line).get("message") or {}).get("content") or []
    return " ".join(" ".join(str(block.get("text")) for block in blocks if block.get("text")).split())


def session_messages(transcript: Path, since: float) -> Iterator[tuple[str, Message]]:
    """Each message of the session from `since` on, with the folder the user sent it from."""
    last_agent_line = b""
    with transcript.open("rb") as lines:
        for line in lines:
            if b'"text"' in line and AGENT_ENTRY.search(line):
                last_agent_line = line
            if b'"tool_use_id"' in line or not USER_ENTRY.search(line):
                continue
            entry = parsed(line)
            try:
                typed = typed_text(entry["message"]["content"]) if is_typed_entry(entry) else queued_prompt(entry)
                words, sent_at = request_text(typed or ""), seconds(entry.get("timestamp"))
                if words and sent_at >= since and not entry.get("isSidechain"):
                    reply = shortened(reply_words(last_agent_line), MAX_REPLY_CHARS)
                    yield str(entry["cwd"]), Message(sent_at, transcript.stem, reply, words)
            except (KeyError, TypeError, AttributeError):
                continue


def project_messages(root: Path, since: float) -> list[Message]:
    """The project's messages from `since` on, oldest first. A forked session starts with a copy of the original's, so of
    two equal ones the first stays."""
    checkouts = project_checkouts(root)
    # Claude Code names a folder of transcripts after the path the sessions start in. The name of a session in a subfolder
    # begins like the project's, and so does the name of a sibling such as `shop-old`: the message's own folder decides.
    beginnings = tuple(re.sub(r"[^A-Za-z0-9]", "-", str(checkout))[:200] for checkout in checkouts)
    message_by_key = {}
    for transcript in sorted(PROJECTS.glob("*/*.jsonl")):
        if not transcript.parent.name.startswith(beginnings) or transcript.stat().st_mtime < since:
            continue
        for sender_folder, message in session_messages(transcript, since):
            folder = Path(os.path.realpath(sender_folder))
            if not checkouts.isdisjoint((folder, *folder.parents)) and is_in_repository(folder, root):
                message_by_key.setdefault((message.sent_at, message.words), message)
    return sorted(message_by_key.values())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Print the messages the user typed in the project's Claude Code sessions.")
    parser.add_argument("--since", type=datetime.fromisoformat, metavar="YYYY-MM-DD",
                        help=f"the first day to read (default: the day of the last checked commit, at most {MAX_DAYS} "
                             "days ago)")
    parser.add_argument("--root", default=".", help="a folder of the project (default: the current one)")
    arguments = parser.parse_args(argv)
    root = main_checkout(arguments.root)
    if root is None:
        parser.error(f"{arguments.root} is outside a git repository")
    since = arguments.since.timestamp() if arguments.since else last_check(root)
    messages = project_messages(root, since)
    for sent_at, session, reply, words in messages:
        print(f"{datetime.fromtimestamp(sent_at):%Y-%m-%d %H:%M}, session {session}",
              *([f"  agent: {reply}"] if reply else []), f"  user: {words}\n", sep="\n")
    print(f"{len(messages)} messages since {datetime.fromtimestamp(since):%Y-%m-%d}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
