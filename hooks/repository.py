"""The git checkout around a folder, for the hooks that must know it on every tool call.

`checkout`, `git_folder` and `common_folder` read the files git leaves on disk, so a hook that has nothing to do starts no
process. A checkout is the main folder of a repository, one of its worktrees, or a submodule.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path


def git(root: Path, *arguments: str) -> str | None:
    """What a git command prints in `root`, or None when it fails."""
    try:
        completed = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *arguments], capture_output=True,
                                   encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode == 0 else None


@lru_cache(maxsize=None)
def checkout(folder: str) -> Path | None:
    """The root of the checkout around `folder`, or None outside a repository and for a folder that is gone."""
    start = Path(folder).expanduser().resolve()
    if not start.is_dir():
        return None
    return next((parent for parent in (start, *start.parents) if (parent / ".git").exists()), None)


def git_folder(root: Path) -> Path:
    """Where git keeps the state of the checkout at `root`, its HEAD and reflog included: `.git`, or the folder the
    `.git` file of a worktree or a submodule names."""
    pointer = root / ".git"
    if pointer.is_dir():
        return pointer
    return (root / pointer.read_text(encoding="utf-8").partition("gitdir:")[2].strip()).resolve()


def common_folder(root: Path) -> Path:
    """The git folder every worktree of the repository shares, with its commits, branches and notes."""
    folder = git_folder(root)
    try:
        return (folder / (folder / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except FileNotFoundError:
        return folder.resolve()


def commit_moment(root: Path, sha: str, second: int) -> float:
    """When the commit was made. Git keeps the `second`, and the file of the commit object the fraction, until git packs
    it: then the end of the second stands for it."""
    try:
        written_at = (common_folder(root) / "objects" / sha[:2] / sha[2:]).stat().st_mtime
    except OSError:
        return second + 1
    return written_at if second <= written_at < second + 1 else second + 1
