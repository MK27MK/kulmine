#!/usr/bin/env python3
"""Note on each commit the session and agent that made it (`commit_notes` in `hooks/settings.py`).

The note is a git note under kulmine's own ref, so the commit message stays as written. `git log --notes=kulmine` shows
it, and `kulmine blame` follows it to the transcripts, which stay on this computer like the note:

    Session: 1c1b44b5-c5a6-4aed-b72c-80f97cd6b293
    Agent: a173a59c1f4689674

It runs after every Bash call, failed ones too, since a command can commit and then fail. It starts no process until the
reflog of a checkout the command worked in has changed since the command began. The reflog then lists the new commits, and
`made_by` tells the command's own from the ones the user made by hand in the same minutes.

A commit amended or rebased, by anyone, keeps its note: git copies it (`notes.rewriteRef`, which the first note sets in
the repository's configuration). A second session that amends the commit adds its own lines. Git replaces the whole
ref at each note, so two hooks that write at once would lose one: each waits for a lock on the shared git folder.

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
from string import Template
from typing import Iterator, NamedTuple

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repository import checkout, common_folder, git, git_folder  # noqa: E402

REF = "refs/notes/kulmine"
# How long after the command's end this hook may start on a busy computer.
START_DELAY_SECONDS = 10
# A file git writes with every line of the reflog: the log itself, or the list of tables of the reftable format.
REFLOGS = ("logs/HEAD", "reftable/tables.list")
MAX_REFLOG_LINES = 500

WORD = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s;&|()<>"'])+"""
ASSIGNMENT = re.compile(rf"(?:^|[\s;&(])(\w+)=({WORD})")
FOLDER = re.compile(rf"(\bcd|\bpushd|\s-C)\s+({WORD})")
# A git command that commits, with its arguments up to the next command.
COMMITTING = re.compile(rf"\bgit\b(?:\s+-[Cc]\s+{WORD}|\s+--?[\w-]+(?:=\S*)?)*\s+"
                        r"(commit|merge|pull|cherry-pick|revert|rebase|am)\b([^;&|\n]*)")
MESSAGE_OPTION = re.compile(r"\s(?:-[a-zA-Z]*m|--message)")
# The line git prints for a new commit: `[main 1a2b3c4] Title`.
PRINTED = re.compile(r"\[[^\]\n]* ([0-9a-f]{4,40})\] ")
# A reflog line of a commit git wrote. The other lines (`checkout`, `reset`, a fast-forward) move HEAD to one it had.
CREATED = re.compile(r"(?:commit|cherry-pick|revert|am)\b|.* \((?:pick|continue|squash|fixup|reword|edit|merge)\): "
                     r"|.*: Merge made by ")


class Commit(NamedTuple):
    sha: str
    action: str  # as the reflog names it: `commit (amend)`, `rebase (pick)`, `merge topic`
    title: str

    def is_kind(self, kinds: set[str]) -> bool:
        """Whether one of the `kinds` makes such a commit: a git command, or `amend` for `git commit --amend`. A merge
        that ends with `git commit` is of both kinds."""
        return "(pick)" not in self.action and not kinds.isdisjoint(re.findall(r"[\w-]+", self.action))


def folders(command: str, cwd: str) -> list[str]:
    """The folders the command may have worked in: `cwd`, each `cd` target and each `git -C` target."""
    variables = dict(os.environ)

    def expanded(word: str) -> str:
        return os.path.expanduser(Template(re.sub(r"[\"']", "", word)).safe_substitute(variables))

    for name, word in ASSIGNMENT.findall(command):
        variables[name] = expanded(word)
    found, current = [cwd], cwd
    for program, word in FOLDER.findall(command):
        found.append(os.path.join(current, expanded(word)))
        if program.strip() != "-C":
            current = found[-1]
    return found


def is_reflog_new(root: Path, start: float) -> bool:
    folder = git_folder(root)
    return any((folder / log).stat().st_mtime >= start for log in REFLOGS if (folder / log).is_file())


def created_since(root: Path, start: float) -> list[Commit]:
    """The commits HEAD's reflog gained since `start`, oldest first."""
    listed = git(root, "log", "--walk-reflogs", "--date=unix", f"--max-count={MAX_REFLOG_LINES}", "--no-show-signature",
                 "--format=%H%x1f%gd%x1f%gs%x1f%s", "HEAD", "--") or ""
    commits = []
    for line in filter(None, listed.split("\n")):
        sha, selector, message, title = line.split("\x1f")
        if CREATED.match(message) and int(re.sub(r"\D", "", selector)) >= int(start):
            commits.append(Commit(sha, message.partition(": ")[0], title))
    return commits[::-1]


def gives_title(command: str, title: str) -> bool:
    """Whether the command holds the title as a quoted string, as a line, or after `-m`."""
    pattern = re.escape(title.replace("\\", "")).replace(r"\ ", r"\s+")
    return bool(title) and re.search(
        rf"""(?:^|["'\n])\s*{pattern}\s*(?:["'\n]|$)|(?:\s-[a-zA-Z]*m|--message)[\s=]+{pattern}(?:[\s;&|)]|$)""",
        command) is not None


def made_by(command: str, printed: str, commits: list[Commit]) -> list[Commit]:
    """The `commits` the command made, told from the ones the user made by hand in the same minutes:

    - the ones git printed, and the ones whose title the command gives;
    - with a git command that gives no title (`git commit --amend --no-edit`, `git merge`), the ones of its kind, unless
      git printed some of that kind: then it printed them all;
    - the ones with the title of a commit above: the command made the commit, then a rebase moved it."""
    command = command.replace("\\\n", " ").replace("\\", "")
    printed_commits = [commit for commit in commits if commit.sha.startswith(tuple(PRINTED.findall(printed)))]
    untitled_kinds = {"amend" if "--amend" in arguments else kind
                      for kind, arguments in COMMITTING.findall(command) if not MESSAGE_OPTION.search(arguments)}
    untitled_kinds -= {kind for kind in untitled_kinds if any(commit.is_kind({kind}) for commit in printed_commits)}
    titles = {commit.title for commit in commits if commit in printed_commits
              or gives_title(command, commit.title) or commit.is_kind(untitled_kinds)}
    return [commit for commit in commits if commit.title in titles]


@contextmanager
def locked(folder: Path) -> Iterator[None]:
    """Let one hook at a time write the notes of the repository whose shared git folder is `folder`."""
    if fcntl is None:
        yield
        return
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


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
                git(root, "-c", "user.name=kulmine", "-c", "user.email=kulmine@localhost",
                    "notes", f"--ref={REF}", "append", "-m", author, commit.sha)


def main() -> None:
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return
    try:
        event = json.load(sys.stdin)
        session, command = event["session_id"], event["tool_input"]["command"]
        start = time.time() - (event.get("duration_ms") or 0) / 1000 - START_DELAY_SECONDS
    except (ValueError, KeyError, TypeError):
        return
    author = f"Session: {session}" + (f"\nAgent: {event['agent_id']}" if event.get("agent_id") else "")
    printed = json.dumps(event.get("tool_response") or event.get("error"), ensure_ascii=False)
    for root in {checkout(folder) for folder in folders(command, event.get("cwd") or os.getcwd())} - {None}:
        if is_reflog_new(root, start):
            commits = made_by(command, printed, created_since(root, start))
            if commits:
                note(root, commits, author)


if __name__ == "__main__":
    with suppress(Exception):  # A missing note is no reason to show the user a traceback after their command.
        main()
