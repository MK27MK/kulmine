"""The git checkout around a folder, for the hooks that must know it on every tool call.

`checkout`, `main_checkout`, `git_folder` and `common_folder` read the files git leaves on disk, so a hook that has nothing
to do starts no process. A checkout is the main folder of a repository, one of its worktrees, or a submodule.
"""

from __future__ import annotations

import os
import re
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
    # Loading this module takes 5 ms, and every hook imports this file: most of them run no git command.
    import subprocess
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


def throwaway_folders(cwd: Path) -> set[Path]:
    """The temporary folders of this computer, whose files are thrown away after use, apart from one that holds `cwd`: a
    session at work there keeps its files."""
    # It takes 8 ms to load, so it waits for its first use, as `subprocess` does in `git`.
    import tempfile
    return {Path(folder).resolve() for folder in (tempfile.gettempdir(), "/tmp")} - {cwd, *cwd.parents}


def is_scratch(file: str, cwd: Path) -> bool:
    """Whether the file is a throwaway one of the session at `cwd`: in a temporary folder, outside any repository."""
    folder = Path(file).resolve().parent
    return not throwaway_folders(cwd).isdisjoint((folder, *folder.parents)) and checkout(str(folder)) is None


def folders_of(command: str, cwd: str) -> set[str]:
    """The folders a shell command can work in: `cwd`, the ones it enters and the ones of the paths it holds."""
    word_by_variable, folder, places = {**os.environ, "PWD": cwd, "OLDPWD": cwd}, cwd, {cwd}
    for variable, assigned, program, target, path in PLACE.findall(QUOTE_INSIDE_PATH.sub("", command)):
        word = Template(re.sub(r"[\"'\\]", "", assigned or target or path)).safe_substitute(word_by_variable)
        if variable:
            word_by_variable[variable] = word
            continue
        place = os.path.join(folder, os.path.expanduser(word))
        places.add(place)
        if program.strip() in ("cd", "pushd"):
            word_by_variable.update(PWD=place, OLDPWD=folder)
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
    return (root / os.fsdecode(pointer.read_bytes()).partition("gitdir:")[2].strip()).resolve()


def common_folder(root: Path) -> Path:
    """The git folder every worktree of the repository shares, with its commits, branches and notes."""
    folder = git_folder(root)
    try:
        return (folder / (folder / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except FileNotFoundError:
        return folder.resolve()


def main_checkout(folder: str) -> Path | None:
    """The main folder of the repository around `folder`, also from one of its worktrees; the checkout itself in a submodule
    and in a worktree of a bare repository. None outside a repository."""
    checkout_root = checkout(folder)
    if checkout_root is None:
        return None
    git_common_folder = common_folder(checkout_root)
    return checkout_root if git_common_folder.name != ".git" or is_bare(git_common_folder) else git_common_folder.parent


def is_bare(git_common_folder: Path) -> bool:
    """Whether the repository is bare. Its `config` says it, or `config.worktree`, where a sparse checkout moves the line."""
    configs = (git_common_folder / file_name for file_name in ("config", "config.worktree"))
    return any(re.search(r"^\s*bare\s*=\s*true\b", config.read_text(encoding="utf-8", errors="replace"), re.M)
               for config in configs if config.is_file())
