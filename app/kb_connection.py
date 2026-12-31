"""Connect a folder of notes as the user's knowledge base (KB), from the KB screen.

The screen proposes the connected folder, the ones Obsidian has opened, or a new empty one. The user marks the private folders before the
connection, so no session reads them meanwhile. The backup and the agent's version of the notes need git: `start_repository`
puts the KB under git, and `connect_remote` gives it a repository on GitHub. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import getpass
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import ai_copy
import kb as kb_module
import kb_backup
import records

# A folder with one of these words in its name starts as private in the form.
PRIVATE_WORDS = frozenset("""
    diary diaries diario diari journal journals health medical medicine therapy salute medicina terapia private personal
    confidential privato privati personale personali riservato password passwords passwort finances taxes finanze tasse
    tagebuch gesundheit privat santé privé salud privado
""".split())
# The settings Obsidian writes at each click, and its trash.
IGNORED_FILES = ".obsidian/workspace*.json\n.trash/\n.DS_Store\n"
FIRST_COMMIT = "KB: put the notes under git"
MINUTES_AT_THE_START = 10
GIT_ADDRESS = re.compile(r"(https://|ssh://|git@)[^\s]+", re.ASCII)
# The number osascript gives when the user closes the window.
WINDOW_CLOSED = "-128"


def looks_private(folder: str) -> bool:
    return bool(PRIVATE_WORDS & {word.casefold() for word in re.split(r"[\W_]+", Path(folder).name)})


def described(folder: Path) -> dict:
    """The path, the name and the number of notes of a folder, with the folders in it the user can mark as private: the ones
    of the first level, and any deeper one whose name looks private."""
    n_of_notes_by_folder: Counter[str] = Counter()
    n_of_notes = 0
    for parent, subfolders, files in os.walk(folder):
        subfolders[:] = [subfolder for subfolder in subfolders if not subfolder.startswith(".")]
        n_of_notes_here = sum(file.endswith(".md") and not file.startswith(".") for file in files)
        n_of_notes += n_of_notes_here
        relative_parent = Path(parent).relative_to(folder)
        for holder in (relative_parent, *relative_parent.parents):
            n_of_notes_by_folder[str(holder)] += n_of_notes_here
    already_private = set(kb_module.excluded(folder))
    shown_folders = already_private | {subfolder for subfolder in kb_module.folders(folder)
                                       if "/" not in subfolder or looks_private(subfolder)}
    return {"path": str(folder), "name": folder.name, "n_of_notes": n_of_notes, "folders": [
        {"path": subfolder, "n_of_notes": n_of_notes_by_folder[subfolder],
         "is_private": subfolder in already_private or looks_private(subfolder)} for subfolder in sorted(shown_folders)]}


def resolved(path: str) -> Path:
    """The folder a path names. An empty path is refused, since it would name the folder the app runs in."""
    if not path.strip():
        raise kb_module.Invalid("Choose a folder, or type its path.")
    return Path(path.strip()).expanduser().resolve()


def existing_folder(path: str) -> Path:
    folder = resolved(path)
    if not folder.is_dir():
        raise kb_module.Invalid(f"No folder at {folder}. Check the path.")
    return folder


def looked_at(path: str) -> dict:
    """The folder at a path the user typed or picked."""
    return described(existing_folder(path))


def new_folder() -> Path:
    """The place of a new KB: the first free name in the user's documents."""
    documents = Path.home() / "Documents"
    candidate_folders = (documents / "Notes", *(documents / f"Notes {number}" for number in range(2, 100)))
    return next(folder for folder in candidate_folders if not folder.exists())


def proposals() -> dict:
    """The folders to choose from, the connected one first."""
    connected = kb_module.connected()
    known_folders = [*([connected] if connected else []), *kb_module.obsidian_folders()]
    folders = dict.fromkeys(Path(folder).resolve() for folder in known_folders)
    return {"folders": [described(folder) for folder in folders], "new_folder": str(new_folder()),
            "has_folder_window": sys.platform == "darwin"}


def picked_folder() -> str:
    """The folder the user picks in the window of macOS, or an empty string when they close it."""
    if sys.platform != "darwin":
        raise kb_module.Invalid("Type the path of the folder.")
    script = 'POSIX path of (choose folder with prompt "Choose the folder of your notes")'
    completed = subprocess.run(["osascript", "-e", "tell me to activate", "-e", script], capture_output=True, text=True)
    if completed.returncode and WINDOW_CLOSED not in completed.stderr:
        raise kb_module.Invalid("macOS opened no window. Type the path of the folder.")
    return completed.stdout.strip()


def connect(path: str, private_folders: list[str] | None = None, is_new: bool = False) -> Path:
    """Connect the folder. `private_folders` replaces the ones it had, and None keeps them. A new folder starts under git."""
    if is_new:
        folder = resolved(path)
        if folder.exists() and any(folder.iterdir()):
            raise kb_module.Invalid(f"{folder} already exists and holds files. Choose it as another folder.")
        folder.mkdir(parents=True, exist_ok=True)
    else:
        folder = existing_folder(path)
    if private_folders is not None:
        kb_module.save_excluded(folder, private_folders)
    kb_module.connect(str(folder))
    if is_new:
        start_repository(folder)
    return folder


def ensure_author(kb: Path) -> None:
    """Give the commits of this KB an author where git has none, as on a computer without any other repository."""
    user = getpass.getuser()
    for setting, text in (("user.name", user), ("user.email", f"{user}@localhost")):
        if ai_copy.git(kb, "config", setting, check=False) is None:
            ai_copy.git(kb, "config", setting, text)


def start_repository(kb: Path) -> None:
    """Put the KB under git, with one commit of the notes as they are now, and turn on the backup."""
    if not ai_copy.is_repository(kb):
        ai_copy.git(kb, "init", "-q", "-b", "main")
        ensure_author(kb)
        if not (kb / ".gitignore").exists():
            (kb / ".gitignore").write_text(IGNORED_FILES, encoding="utf-8")
        ai_copy.git(kb, "add", "-A")
        ai_copy.network_git(kb, "commit", "-q", "--allow-empty", "-m", FIRST_COMMIT)
    if not kb_backup.minutes_between_backups(kb):
        kb_backup.choose_minutes(MINUTES_AT_THE_START)


def connect_remote(kb: Path, address: str) -> None:
    """Give the KB a repository on GitHub, and back up to it at once. A refused address leaves the KB as it was."""
    if not GIT_ADDRESS.fullmatch(address):
        raise kb_module.Invalid("Paste the address of the repository, such as `https://github.com/you/notes.git`.")
    if kb_backup.remote_of(kb):
        raise kb_module.Invalid("The notes already have a repository.")
    ai_copy.git(kb, "remote", "add", "origin", address)
    try:
        ai_copy.network_git(kb, "fetch", "-q", "origin")
        for branch in ai_copy.git(kb, "for-each-ref", "--format=%(refname)", "refs/remotes/origin").split():
            # The user's records share no commit with their notes.
            if branch != records.REMOTE_BRANCH and ai_copy.git(kb, "merge-base", branch, "HEAD", check=False) is None:
                raise kb_module.Invalid("That repository holds files of its own. Create an empty one for the notes.")
        kb_backup.back_up(kb)
    except (kb_module.Invalid, ai_copy.Invalid, OSError):
        ai_copy.git(kb, "remote", "remove", "origin")
        raise
    kb_backup.back_up_and_record(kb)
    if not kb_backup.minutes_between_backups(kb):
        kb_backup.choose_minutes(MINUTES_AT_THE_START)
