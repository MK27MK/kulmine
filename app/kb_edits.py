"""The user's edits of the agent's notes, as corrections: read from the commits the knowledge base (KB) screen makes on
the agent's branch.

Each change of the user in AI KB is a commit on the branch `ai` with a trailer, `Kulmine-Edit: <note>` (`kb_sides`). An
edit corrects the agent only where the agent had written: a file that still held the user's own version is left out, and
so are the notes that a rename or a move changed in their links alone. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import ai_copy
import kb_version
import note_text

# The trailer of a commit the user made on the agent's branch from the KB screen: the next edit of the same note joins
# it, until GitHub has it.
EDIT_TRAILER = "Kulmine-Edit: "
# A longer change is cut, and its commit shows the rest.
MAX_CHANGE_CHARS = 4000
COMMIT = re.compile(r"^\x1e(?P<commit>[0-9a-f]+)\x1f(?P<parent>[0-9a-f]*)[^\x1f]*\x1f(?P<time>\d+)\x1f(?P<message>.*?)\x1f$",
                    re.M | re.S)
PATH_LINE = re.compile(r"^(?P<side>---|\+\+\+|rename from|rename to) (?P<path>.*?)\t?$", re.M)


@dataclass
class EditedFile:
    """One file of an edit: its path before ("" for a new file), its path after ("" for a deleted one) and the changed
    lines."""

    old_path: str = ""
    new_path: str = ""
    hunks: str = ""

    @property
    def path(self) -> str:
        return self.new_path or self.old_path

    @property
    def is_renamed(self) -> bool:
        return bool(self.old_path and self.new_path and self.old_path != self.new_path)

    @property
    def is_only_links(self) -> bool:
        """Whether the edit left every line as it was, apart from the targets of its links."""
        lines_by_sign: dict[str, list[str]] = {"-": [], "+": []}
        for line in self.hunks.splitlines():
            if line[:1] in lines_by_sign:
                lines_by_sign[line[0]].append(without_link_targets(line[1:]))
        return lines_by_sign["-"] == lines_by_sign["+"]


@dataclass
class Edit:
    commit: str
    parent: str
    made_at: int
    message: str
    files: list[EditedFile] = field(default_factory=list)

    @property
    def id(self) -> str:
        """The commit before, the author's time and the trailer stay the same when the next keys typed in the note join
        the commit."""
        edited_note = self.message.strip().rpartition(EDIT_TRAILER)[2]
        return hashlib.sha256(f"{self.parent} {self.made_at} {edited_note}".encode()).hexdigest()[:12]


def without_link_targets(line: str) -> str:
    return note_text.MARKDOWN_LINK.sub(r"\1\3", note_text.WIKILINK.sub(r"\1\3", line))


def edits(kb: Path, commits: str = ai_copy.AI_BRANCH, skipped_ids: Collection[str] = ()) -> Iterator[Edit]:
    """The user's edits of the agent's text among `commits`, a branch or a range, newest first. The private folders stay
    out."""
    if not ai_copy.is_repository(kb) or not ai_copy.commit_id(kb, ai_copy.AI_BRANCH):
        return
    pathspec = ["--", ".", *(f":(exclude,literal){folder}" for folder in ai_copy.excluded_folders(kb))]
    log = _git(kb, "log", commits, f"--grep=^{EDIT_TRAILER}", "--format=%x1e%H%x1f%P%x1f%at%x1f%B%x1f", "-p", "-U1", "-M",
               "--no-color", "--no-ext-diff", "--no-textconv", *pathspec)
    commit_lines = list(COMMIT.finditer(log))
    patch_ends = [next_commit_line.start() for next_commit_line in commit_lines[1:]] + [len(log)]
    for commit_line, patch_end in zip(commit_lines, patch_ends):
        edit = Edit(commit_line["commit"], commit_line["parent"], int(commit_line["time"]), commit_line["message"],
                    edited_files(log[commit_line.end():patch_end]))
        if edit.id in skipped_ids:
            continue
        if any(file.is_renamed for file in edit.files):
            edit.files = [file for file in edit.files if file.is_renamed or not file.is_only_links]
        paths_of_agent = _paths_written_by_agent(kb, edit.parent, pathspec)
        edit.files = [file for file in edit.files if file.old_path in paths_of_agent or file.new_path in paths_of_agent]
        if edit.files:
            yield edit


def edited_files(patch: str) -> list[EditedFile]:
    """The notes a patch of git changes; an image or a PDF has no lines to show."""
    files = []
    for file_patch in re.split(r"^diff --git .*\n", patch, flags=re.M)[1:]:
        header, separator, hunks = file_patch.partition("\n@@ ")
        edited_file = EditedFile(hunks=separator.lstrip("\n") + hunks.rstrip("\n"))
        for line in PATH_LINE.finditer(header):
            path = _unquoted(line["path"])
            if not line["side"].startswith("rename"):
                path = "" if path == "/dev/null" else path[2:]  # Without git's `a/` or `b/`.
            if line["side"] in ("---", "rename from"):
                edited_file.old_path = path
            else:
                edited_file.new_path = path
        if edited_file.path.casefold().endswith(kb_version.NOTE_SUFFIXES):
            files.append(edited_file)
    return files


def as_correction(kb: Path, edit: Edit) -> dict:
    """The edit as `corrections` lists it."""
    copy = ai_copy.copy_path(kb)
    changes = []
    for file in edit.files:
        changes += [f"{file.old_path} → {file.new_path}" if file.is_renamed else file.path, *filter(None, [file.hunks])]
    change = "\n".join(changes)
    if len(change) > MAX_CHANGE_CHARS:
        change = f"{change[:MAX_CHANGE_CHARS]}…\n(the rest: git -C {copy} show {edit.commit[:12]})"
    return {"id": edit.id, "at": datetime.fromtimestamp(edit.made_at, timezone.utc).isoformat(), "project": str(kb),
            "place": str(copy / edit.files[0].path), "change": change}


def last_edit_id(kb: Path) -> str:
    """The id of the user's edit at the head of the agent's branch; "" when that commit corrects nothing of the agent's."""
    return next((edit.id for edit in edits(kb, f"{ai_copy.AI_BRANCH}~1..{ai_copy.AI_BRANCH}")), "")


def _paths_written_by_agent(kb: Path, commit: str, pathspec: list[str]) -> set[str]:
    """The files whose version at `commit` of the agent's branch differs from the user's version it had last taken in."""
    user_versions = [version for version in (ai_copy.SNAPSHOT_REF, "HEAD") if ai_copy.commit_id(kb, version)]
    shared_commit = _git(kb, "merge-base", commit, *user_versions).strip()
    listing = _git(kb, "diff", "--name-only", "--no-renames", "-z", shared_commit, commit, *pathspec) if shared_commit \
        else _git(kb, "ls-tree", "-r", "-z", "--name-only", commit)
    return set(filter(None, listing.split("\0")))


def _git(kb: Path, *arguments: str) -> str:
    """The output of git, with a stand-in for each byte outside UTF-8; "" when git finds nothing."""
    completed = subprocess.run([*ai_copy.GIT, "-C", str(kb), *arguments], capture_output=True, encoding="utf-8",
                               errors="replace")
    return completed.stdout if completed.returncode == 0 else ""


def _unquoted(path: str) -> str:
    """A path as it is on disk: git puts one with a quote or a backslash in quotes, with those two escaped."""
    return re.sub(r"\\(.)", r"\1", path[1:-1]) if path.startswith('"') else path
