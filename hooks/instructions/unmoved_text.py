"""The `CLAUDE.md` files whose text waits to move into their `AGENTS.md`, in every project of the app's sidebar.

`kulmine harness claude-md --everywhere` prints them for the maintenance (`skills/self-improvement/maintenance/maintenance.md`). The
maintenance moves each one on a branch cut from the project's default branch, so this module reads the files on that branch
and not in the folder the user has open. A file somebody else is changing comes with the reason to leave it alone: a move
would collide with that change.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HOOKS), str(HOOKS / "instructions"), str(HOOKS.parent / "app")]
import harness_files  # noqa: E402
from repository import git  # noqa: E402

APPROVALS = ".kulmine/approvals.json"
LINK_MODE = "120000"


@dataclass(frozen=True)
class UnmovedText:
    project: Path
    branch: str
    path: str
    reason_to_leave: str | None

    def __str__(self) -> str:
        verdict = f"leave: {self.reason_to_leave}" if self.reason_to_leave else f"move: on a branch cut from {self.branch}"
        return f"{self.project}\t{self.path}\t{verdict}"


def default_branch(project: Path) -> str | None:
    """The branch new work starts from: the local one when it holds all of the remote's, or else the remote's. None in a
    repository without either."""
    remote_branch = (git(project, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD") or "").strip()
    names = [remote_branch.partition("/")[2]] if remote_branch else ["main", "master"]
    local_branch = next((name for name in names if git(project, "rev-parse", "-q", "--verify", f"refs/heads/{name}")), None)
    if local_branch and (not remote_branch or git(project, "merge-base", "--is-ancestor", remote_branch, local_branch) is not None):
        return local_branch
    return remote_branch or None


def shared_path(path: str) -> str:
    return os.path.normpath(harness_files.shared_file(Path(path)))


def own_text(project: Path, commit: str, path: str) -> str | None:
    """The text a `CLAUDE.md` holds beside its import in a commit; None where the commit lacks the file."""
    text_at_commit = git(project, "show", f"{commit}:{path}")
    return None if text_at_commit is None else harness_files.text_beside_import(text_at_commit, harness_files.import_line(Path(path)))


def claude_files_with_text(project: Path, branch: str) -> list[str]:
    """The paths of the `CLAUDE.md` files with text of their own on the branch, without links and copied libraries."""
    entries = [entry.partition("\t") for entry in (git(project, "ls-tree", "-rz", branch) or "").split("\0") if entry]
    mode_by_path = {path: mode_type_and_hash.split()[0] for mode_type_and_hash, _, path in entries}
    return [path for path, mode in mode_by_path.items()
            if Path(path).name == "CLAUDE.md" and LINK_MODE not in (mode, mode_by_path.get(shared_path(path)))
            and not harness_files.LIBRARY_FOLDERS & set(Path(path).parts) and own_text(project, branch, path)]


def checkouts(project: Path) -> dict[Path, str]:
    """The commit of each folder where the project is checked out: the main one and its worktrees."""
    entries = [dict(line.partition(" ")[::2] for line in entry.splitlines())
               for entry in (git(project, "worktree", "list", "--porcelain") or "").split("\n\n")]
    return {Path(entry["worktree"]): entry["HEAD"] for entry in entries if "HEAD" in entry and Path(entry["worktree"]).is_dir()}


def reason_to_leave(project: Path, branch: str, path: str) -> str | None:
    """Why a move of the file's text would repeat or collide with somebody's work, or None."""
    files = [path, shared_path(path)]

    def is_changed(start: str, commit: str, *changed_files: str) -> bool:
        """Whether the commits `start` lacks change the files. A doubt, as with an unknown commit, counts."""
        return git(project, "diff", "--name-only", f"{start}...{commit}", "--", *changed_files) != ""

    for branch_name in (git(project, "for-each-ref", "--format=%(refname:short)", "refs/heads") or "").split():
        # Text the default branch got after the move is still to move, on that same branch.
        if (own_text(project, branch_name, path) == "" and is_changed(branch, branch_name, *files)
                and not is_changed(branch_name, branch, path)):
            return f"the branch {branch_name} already moves it"
    # The move takes the approvals of the file along.
    has_approvals = f'"{path}"' in (git(project, "show", f"{branch}:{APPROVALS}") or "")
    for folder, commit in checkouts(project).items():
        if git(folder, "status", "--porcelain", "--", *files, *([APPROVALS] if has_approvals else [])) != "":
            return f"uncommitted changes in {folder}"
        if is_changed(branch, commit, *files):
            return f"the commits of {folder} change it too"
    return None


def everywhere() -> Iterator[UnmovedText]:
    import projects  # noqa: PLC0415

    for project in projects.listed():
        branch = default_branch(project)
        for path in claude_files_with_text(project, branch) if branch else ():
            yield UnmovedText(project, branch, path, reason_to_leave(project, branch, path))
