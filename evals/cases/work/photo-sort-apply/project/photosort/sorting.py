"""Plans and makes the moves."""
import filecmp
import shutil
from pathlib import Path

from photosort.days import day_of, folder_of
from photosort.journal import clear_journal, read_journal, write_journal

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".heic", ".cr3", ".arw", ".mp4", ".mov"}


def photos_in(folder):
    return sorted(path for path in Path(folder).rglob("*") if path.is_file() and path.suffix.lower() in PHOTO_SUFFIXES)


def free_target(photo, target, taken):
    """The target, numbered when another photo has the name; None when the photo is already there."""
    candidate, number = target, 1
    while candidate.exists() or candidate in taken:
        if candidate.exists() and filecmp.cmp(photo, candidate, shallow=False):
            return None
        number += 1
        candidate = target.with_name(f"{target.stem}-{number}{target.suffix}")
    return candidate


def plan_moves(source, archive):
    moves, taken = [], set()
    for photo in photos_in(source):
        target = free_target(photo, Path(archive) / folder_of(day_of(photo)) / photo.name, taken)
        if target:
            moves.append((photo, target))
            taken.add(target)
    return moves


def sort_photos(source, archive, dry_run=False):
    """The moves of the batch; with dry_run they are only planned."""
    archive = Path(archive)
    moves = plan_moves(source, archive)
    if dry_run or not moves:
        return moves
    for photo, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(photo, target)
    write_journal(archive, moves)
    return moves


def undo(archive):
    """Puts the last batch back. Returns how many photos."""
    entries = read_journal(archive)
    for entry in entries:
        Path(entry["from"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(entry["to"], entry["from"])
    clear_journal(archive)
    return len(entries)
