"""The git checkout around a folder, for the hooks that must know it on every tool call.

`checkout`, `git_folder` and `common_folder` read the files git leaves on disk, so a hook that has nothing to do starts no
process. A checkout is the main folder of a repository, one of its worktrees, or a submodule.
"""

from __future__ import annotations

import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from string import Template

# A word of a shell command.
WORD = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s;&|()<>"'])+"""
# A git command up to its subcommand.
GIT = rf"\bgit\b(?:\s+-[Cc]\s+{WORD}|\s+--?[\w-]+(?:=\S*)?)*\s+"
# A variable the command sets, a folder it enters, or the folder of a path it holds.
PLACE = re.compile(rf"""(?:^|[\s;&(])(\w+)=(?=({WORD}))|(\bcd|\bpushd|\s-C)\s+({WORD})|((?:[^\s"'`=;|&<>(),:]*/)+)""")
QUOTE_INSIDE_PATH = re.compile(r"""(?<=[\w}])["'](?=/)""")  # As in `"$ROOT"/cart.py`.


def git(root: Path, *arguments: str) -> str | None:
    """The output of a git command run in `root`, or None when it fails."""
    try:
        completed = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *arguments], capture_output=True,
                                   encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode == 0 else None


@lru_cache(maxsize=None)
def checkout(folder: str) -> Path | None:
    """The root of the checkout around `folder`, or None outside a repository and for a folder that is gone."""
    if not os.path.isdir(folder):
        return None
    start = Path(folder).resolve()
    return next((parent for parent in (start, *start.parents) if (parent / ".git").exists()), None)


def folders_of(command: str, cwd: str) -> set[str]:
    """The folders a shell command can work in: `cwd`, the ones it enters and the ones of the paths it holds."""
    word_by_variable, folder, places = dict(os.environ), cwd, {cwd}
    for variable, assigned, program, target, path in PLACE.findall(QUOTE_INSIDE_PATH.sub("", command)):
        word = Template(re.sub(r"[\"'\\]", "", assigned or target or path)).safe_substitute(word_by_variable)
        if variable:
            word_by_variable[variable] = word
            continue
        place = os.path.join(folder, os.path.expanduser(word))
        places.add(place)
        if program.strip() in ("cd", "pushd"):
            folder = place
    return places


def checkouts_of(command: str, cwd: str) -> set[Path]:
    """The checkouts a shell command can work in."""
    return {checkout(folder) for folder in folders_of(command, cwd)} - {None}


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
