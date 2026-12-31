#!/usr/bin/env python3
"""Note on each commit the session and agent that made it (`commit_notes` in `hooks/switches.py`).

The note is a git note under kulmine's own ref, so the commit message stays as written. `git log --notes=kulmine` shows
it, and `kulmine blame` follows it to the transcripts, which stay on this computer like the note:

    Session: 1c1b44b5-c5a6-4aed-b72c-80f97cd6b293
    Agent: a173a59c1f4689674

It runs after every Bash call, failed ones too, since a command can commit and then fail. It starts no process until the
reflog of a checkout the command worked in has changed since the command began. The reflog then lists the new commits, and
`made_by` tells the command's own from the ones the user made by hand meanwhile. A commit made in the background, or by a
script whose output lacks git's line on it, stays without a note.

When anyone amends or rebases a commit, git copies its note to the new one (`notes.rewriteRef`, which the first note sets
in the repository's configuration). A second session that amends the commit adds its own lines. Git replaces the whole
ref at each note, so two hooks that write at once would lose one: each waits for a lock on the shared git folder. The ref
keeps no history, so `git log --all` shows one more commit for all the notes.

Silent in a cloud session: its commits carry a `Claude-Session` line, and its transcript is on claude.ai.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from contextlib import contextmanager, suppress
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterator, NamedTuple

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repository import GIT, checkouts_of, common_folder, git, git_folder  # noqa: E402
from transcript import calls_in, entries_with, seconds, session_transcripts  # noqa: E402

REF = "refs/notes/kulmine"
IDENTITY = ("-c", "user.name=kulmine", "-c", "user.email=kulmine@localhost")
# How long after the command's end this hook may start on a busy computer.
START_DELAY_SECONDS = 10
# A file git writes with every line of the reflog: the log itself, or the list of tables of the reftable format.
REFLOGS = ("logs/HEAD", "reftable/tables.list")
MAX_REFLOG_LINES = 500

# The subcommand of a git command and its arguments, up to the next command.
GIT_COMMAND = re.compile(GIT + r"([\w-]+)([^;&|\n]*)")
# The start of the message a git command gives, up to a part only the shell can compute. `cherry-pick -m 1` gives none.
MESSAGE = re.compile(r"""\s(?:-[a-zA-Z]*m|--message)[\s=]*(?:"([^"`$]*)|'([^']*)|([^\s"'`$\d][^\s"'`$]*))""")
# The git commands that make one commit each time they run, and the words of a command that runs others many times.
SINGLE_KINDS = {"commit", "amend", "merge"}
LOOP = re.compile(r"\b(do|xargs)\b")
# The line git prints for a new commit: `[main 1a2b3c4] Title`.
PRINTED = re.compile(r"\[[^\]\n]* ([0-9a-f]{4,40})\] ")
# A reflog line of a commit git wrote. The other lines (`checkout`, `reset`, a fast-forward) move HEAD to one it had.
CREATED = re.compile(r"(?:commit|cherry-pick|revert|am)\b|.* \((?:pick|continue|squash|fixup|reword|edit|merge)\): "
                     r"|.*: Merge made by ")


class Commit(NamedTuple):
    sha: str
    action: str  # as the reflog names it: `commit (amend)`, `rebase (pick)`, `merge topic`
    title: str

    def is_kind(self, kind: str) -> bool:
        """Whether this kind of git command makes such a commit; `amend` stands for `git commit --amend`. A merge that ends
        with `git commit` is of both kinds."""
        words = re.findall(r"[\w-]+", self.action)
        return "pick" not in words and kind in (["amend"] if "amend" in words else words)


def is_reflog_new(root: Path, start: float) -> bool:
    folder = git_folder(root)
    return any((folder / log).stat().st_mtime >= start for log in REFLOGS if (folder / log).is_file())


def called_at(event: dict) -> float:
    """When the agent called the command, from its transcript; 0 while Claude Code has not written the call there yet."""
    author = f"agent-{event['agent_id']}" if event.get("agent_id") else event["session_id"]
    call_ids = {event["tool_use_id"]} if event.get("tool_use_id") else set()
    return next((seconds(entry.get("timestamp")) for transcript in session_transcripts(event.get("transcript_path"))
                 if transcript.stem == author for entry in entries_with(transcript, call_ids) if calls_in(entry)), 0)


def command_start(event: dict) -> float:
    """When the command began: the time of its call, or the earliest one its duration allows."""
    return called_at(event) or time.time() - (event.get("duration_ms") or 0) / 1000 - START_DELAY_SECONDS


def created_since(root: Path, start: float) -> list[Commit]:
    """The commits HEAD's reflog gained since `start`, oldest first."""
    reflog = git(root, "log", "--walk-reflogs", "--date=unix", f"--max-count={MAX_REFLOG_LINES}", "--no-show-signature",
                 "--format=%H%x1f%gd%x1f%gs%x1f%s", "HEAD", "--") or ""
    commits = []
    for line in filter(None, reflog.split("\n")):
        sha, selector, message, title = line.split("\x1f")
        if CREATED.match(message) and int(re.sub(r"\D", "", selector)) >= int(start):
            commits.append(Commit(sha, message.partition(": ")[0], title))
    return commits[::-1]


def made_by(command: str, printed: str, commits: list[Commit]) -> list[Commit]:
    """The `commits` the command made, told from the ones the user made by hand while it ran. Git printed them, or a git
    command in it made them: `git commit` and `git merge` one at most, the last with the title they give or of their kind,
    and a loop, or a command such as `git cherry-pick`, all of its kind."""
    command = command.replace("\\\n", " ").replace("\\", "")
    shas = tuple(PRINTED.findall(printed))
    # The commits git printed come first, then the latest.
    unclaimed = sorted(commits[::-1], key=lambda commit: commit.sha.startswith(shas), reverse=True)
    made = [commit for commit in commits if commit.sha.startswith(shas)]
    for kind, arguments in GIT_COMMAND.findall(command):
        kind = "amend" if "--amend" in arguments else kind
        message = MESSAGE.search(arguments)
        title = "".join(filter(None, message.groups())).strip() if message else ""
        titled = [commit for commit in unclaimed if title in commit.title]
        # An alias, as in `git ci -m`, hides the kind: then the title alone counts.
        matching = [commit for commit in titled if commit.is_kind(kind)] or (titled if title else [])
        claimed = matching[:1] if (title or kind in SINGLE_KINDS) and not LOOP.search(command) else matching
        made += claimed
        unclaimed = [commit for commit in unclaimed if commit not in claimed]
    # The command made a commit, then moved it with a rebase.
    titles = {commit.title for commit in made}
    return [commit for commit in commits if commit in made or ("(pick)" in commit.action and commit.title in titles)]


@contextmanager
def locked(folder: Path) -> Iterator[None]:
    """Let one hook at a time write the notes of the repository whose shared git folder is `folder`."""
    if fcntl is None:
        yield
        return
    open_folder = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(open_folder, fcntl.LOCK_EX)
        yield
    finally:
        os.close(open_folder)


def follow_rewrites(root: Path) -> None:
    """Have git copy the note to the commit an amend or a rebase writes in place of the noted one."""
    patterns = (git(root, "config", "--get-all", "notes.rewriteRef") or "").split()
    if not any(fnmatch(REF, pattern) for pattern in patterns):
        git(root, "config", "--add", "notes.rewriteRef", REF)


def note(root: Path, commits: list[Commit], author: str) -> None:
    """Add `author` to the note of each commit that lacks it."""
    with locked(common_folder(root)):
        follow_rewrites(root)
        for commit in commits:
            authors = (git(root, "notes", f"--ref={REF}", "show", commit.sha) or "").strip().split("\n\n")
            if author not in authors:
                git(root, *IDENTITY, "notes", f"--ref={REF}", "append", "-m", author, commit.sha)
        only_commit = git(root, *IDENTITY, "commit-tree", f"{REF}^{{tree}}", "-m", "Session of each commit")
        if only_commit:
            git(root, "update-ref", REF, only_commit.strip())


def main() -> None:
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return
    try:
        event = json.load(sys.stdin)
        session, command = event["session_id"], event["tool_input"]["command"]
    except (ValueError, KeyError, TypeError):
        return
    # Claude Code may leave the duration out: then every reflog counts as new.
    earliest = time.time() - event["duration_ms"] / 1000 - START_DELAY_SECONDS if event.get("duration_ms") is not None else 0
    roots = [root for root in checkouts_of(command, event.get("cwd") or os.getcwd()) if is_reflog_new(root, earliest)]
    if not roots:
        return
    start = max(earliest, called_at(event))  # The call waited for a permission, or the hook started at once.
    author = f"Session: {session}" + (f"\nAgent: {event['agent_id']}" if event.get("agent_id") else "")
    printed = json.dumps(event.get("tool_response") or event.get("error"), ensure_ascii=False)
    for root in roots:
        commits = made_by(command, printed, created_since(root, start))
        if commits:
            note(root, commits, author)


if __name__ == "__main__":
    with suppress(Exception):  # A missing note is no reason to show the user a traceback after their command.
        main()
