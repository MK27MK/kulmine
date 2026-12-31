"""One version of the knowledge base (KB) at one moment, the user's or the agent's, read from the disk or from a git
commit: its files, the notes' text and ids, and the file each link reaches.

`paired` finds the same note in two versions, wherever each keeps it, and a `Translation` rewrites the links of a text
from the names of one version to the names of another. The notes of a private folder, one the user excluded, are never
opened: a version knows their paths alone. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import kb
import note_text

NOTE_SUFFIXES = (".md", ".html", ".htm")
REGULAR_FILE = "100644"
# Two notes without an id count as the same one, moved and edited, when they share this part of their lines: the
# threshold of git's own rename detection.
MIN_SHARED_LINES = 0.5
# Beyond this many pairs of notes to compare, notes without ids stay apart: git gives up on renames the same way.
MAX_COMPARED_PAIRS = 40_000


class File(NamedTuple):
    mode: str
    blob: str
    """The id git gives the content: two files with the same content have the same one, on the disk or in a commit."""


def blob_id(content: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def folder_of(path: str) -> str:
    return path.rpartition("/")[0]


def name_of(path: str) -> str:
    return path.rpartition("/")[2]


def joined(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


def is_under(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + "/")


def is_hidden(path: str) -> bool:
    """Whether the file sits in a folder of another program's settings, or is one itself: `.obsidian/app.json`."""
    return path.startswith(".") or "/." in path


def stored_path(shown_path: str) -> str:
    """The path on the disk of a skill the user knows at `shown_path` (`kb.shown_path`). Out of the folder of the skills it is a
    note like any other."""
    skill_name = note_text.skill_name(name_of(link_name(shown_path))) if folder_of(shown_path) == kb.SKILLS else ""
    return f"{kb.SKILLS}/{skill_name}/{kb.SKILL_FILE}" if skill_name else shown_path


def link_name(path: str) -> str:
    """The path as a link writes it: a note without its `.md`."""
    return path[:-3] if path.casefold().endswith(".md") else path


class Version:
    def __init__(self, files: dict[str, File], contents: Callable[[Iterable[str]], dict[str, bytes]],
                 private_folders: Iterable[str] = (), attachments: str = "", folders: Iterable[str] = ()) -> None:
        """`contents` returns the content of the blobs it is asked for; `attachments` is the folder where pasted images
        go; `folders`, for a version read from the disk, has the empty folders too."""
        self.files = files
        self.folders = tuple(folders)
        self.private_folders = tuple(private_folders)
        self.attachments = attachments
        self.contents = contents
        self.text_by_blob: dict[str, str] | None = None
        self.paths_by_name: dict[str, list[str]] = {}
        self.notes_by_name: dict[str, list[str]] = {}
        self.path_by_comparable: dict[str, str] = {}
        for path in files:
            self.path_by_comparable[kb.comparable(path)] = path
            if is_hidden(path):
                continue
            self.paths_by_name.setdefault(kb.comparable(name_of(path)), []).append(path)
            if path.endswith(".md"):
                self.notes_by_name.setdefault(kb.comparable(name_of(path)[:-3]), []).append(path)
        self.notes = sorted(path for path in files if path.casefold().endswith(NOTE_SUFFIXES) and self.is_open(path))
        self._note_paths = frozenset(self.notes)
        self._ids: dict[str, str] | None = None

    def is_private(self, path: str) -> bool:
        """Whether the user excluded the file from kulmine, alone or with its folder."""
        return any(is_under(path, folder) for folder in self.private_folders)

    def is_open(self, path: str) -> bool:
        """Whether kulmine may read the file: a private one and the hidden ones, settings of other programs, stay
        closed."""
        return not self.is_private(path) and not is_hidden(path)

    def is_note(self, path: str) -> bool:
        return path in self._note_paths

    def text(self, path: str) -> str:
        if not self.is_open(path):
            raise kb.Invalid(f"{path} is private.")
        if self.text_by_blob is None:
            blobs = {self.files[note].blob for note in self.notes}
            self.text_by_blob = {blob: content.decode("utf-8", errors="surrogateescape")
                                 for blob, content in self.contents(blobs).items()}
        return self.text_by_blob[self.files[path].blob]

    @property
    def ids(self) -> dict[str, str]:
        """The id of each note that has one, by path."""
        if self._ids is None:
            self._ids = {path: note_id for path in self.notes if (note_id := note_text.id_of(path, self.text(path)))}
        return self._ids

    def paths_by_id(self) -> dict[str, list[str]]:
        paths: dict[str, list[str]] = {}
        for path, note_id in self.ids.items():
            paths.setdefault(note_id, []).append(path)
        return paths

    def paths_holding_id(self, note_id: str) -> list[str]:
        """The notes whose own id this is, or else the skills that hold it as their second one (`note_text.ids_of`)."""
        return self.paths_by_id().get(note_id) or [
            path for path in self.notes if kb.is_skill_file(path) and note_id in note_text.ids_of(path, self.text(path))]

    def path_like(self, path: str) -> str | None:
        """The version's own spelling of `path`, whose case and accents a disk may write another way."""
        return path if path in self.files else self.path_by_comparable.get(kb.comparable(path))

    def reached(self, target: str, linking_path: str) -> str | None:
        """The file a link reaches from the note at `linking_path`, as Obsidian finds it; None when there is none."""
        note = kb.link_destination(target, linking_path, self.notes_by_name)
        namesakes = self.paths_by_name.get(kb.comparable(name_of(target.strip())), [])
        if note or not namesakes:
            return note
        folder = folder_of(linking_path)
        path = kb.from_folder(folder, target.strip()).removeprefix("/")
        for candidate in (path, joined(folder, path), joined(self.attachments, path)):
            if (found := self.path_like(candidate)) in namesakes:
                return found
        ending = [namesake for namesake in namesakes if kb.comparable(namesake).endswith("/" + kb.comparable(path))]
        return min(ending, key=lambda file: (not is_under(file, folder) if folder else False, file.count("/"), file),
                   default=None)

    def link_to(self, path: str, linking_path: str, written: str = "") -> str:
        """The words a link in `linking_path` uses to reach `path`: the ones already `written` when they still do, the
        bare name when it is enough, the whole path otherwise."""
        if written and self.reached(written, linking_path) == path:
            return written
        name = link_name(path)
        # Every skill's file is called `SKILL.md`: its bare name says nothing.
        is_bare = "/" not in written and not kb.is_skill_file(path)
        return name_of(name) if is_bare and self.reached(name_of(name), linking_path) == path else name


def git_version(repository: Path, commit: str, private_folders: Iterable[str] = (), attachments: str = "") -> Version:
    """The KB as a commit holds it."""
    listing = subprocess.run(["git", "-C", str(repository), "ls-tree", "-r", "-z", commit], capture_output=True,
                             check=True).stdout.decode("utf-8", errors="surrogateescape")
    files = {}
    for entry in filter(None, listing.split("\0")):
        description, path = entry.split("\t", 1)
        mode, _, blob = description.split()
        files[path] = File(mode, blob)
    return Version(files, lambda blobs: read_blobs(repository, blobs), private_folders, attachments)


def read_blobs(repository: Path, blobs: Iterable[str]) -> dict[str, bytes]:
    asked = sorted(set(blobs))
    if not asked:
        return {}
    answer = subprocess.run(["git", "-C", str(repository), "cat-file", "--batch"], capture_output=True, check=True,
                            input="".join(f"{blob}\n" for blob in asked).encode()).stdout
    contents, position = {}, 0
    for blob in asked:
        line_end = answer.index(b"\n", position)
        size = int(answer[position:line_end].split()[2])
        contents[blob] = answer[line_end + 1:line_end + 1 + size]
        position = line_end + 1 + size + 1
    return contents


class DiskCache:
    """The content id of each file of a folder, computed again only for the files changed since the last reading."""

    def __init__(self) -> None:
        self.latest: Version | None = None
        self.known: dict[str, tuple[tuple[int, int, int], str]] = {}
        self.content_by_blob: dict[str, bytes] = {}

    def version(self, folder: Path, private_folders: Iterable[str] = (), attachments: str = "") -> Version:
        """The KB as the disk holds it, the same object as last time when nothing changed. The files of a private folder
        carry an empty content id, since nothing opens them."""
        private = tuple(private_folders)
        folders: list[str] = []
        files: dict[str, File] = {}
        known: dict[str, tuple[tuple[int, int, int], str]] = {}
        for parent, children, names in os.walk(folder):
            children[:] = sorted(child for child in children if not child.startswith("."))
            relative = os.path.relpath(parent, folder)
            folders += [child if relative == "." else f"{relative}/{child}" for child in children]
            for name in names:
                if name.startswith("."):
                    continue
                path = name if relative == "." else f"{relative}/{name}"
                if any(is_under(path, private_folder) for private_folder in private):
                    files[path] = File(REGULAR_FILE, "")
                    continue
                try:
                    stat = os.stat(os.path.join(parent, name))
                    signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
                    if self.known.get(path, (None, ""))[0] == signature:
                        known[path] = self.known[path]
                    else:
                        content = Path(parent, name).read_bytes()
                        known[path] = (signature, blob_id(content))
                        if path.casefold().endswith(NOTE_SUFFIXES):
                            self.content_by_blob[known[path][1]] = content
                except OSError:
                    continue
                files[path] = File(REGULAR_FILE, known[path][1])
        self.known = known
        kept = {file.blob for file in files.values()}
        self.content_by_blob = {blob: content for blob, content in self.content_by_blob.items() if blob in kept}
        content_by_blob = self.content_by_blob
        latest = self.latest
        if latest is None or (latest.files, latest.folders, latest.private_folders, latest.attachments) != (
                files, tuple(folders), private, attachments):
            self.latest = Version(files, lambda blobs: {blob: content_by_blob[blob] for blob in blobs}, private,
                                  attachments, folders)
        return self.latest


# ---------------------------------------------------------------------------------------------------------------------
# The same note in two versions.

def paired(one: Version, other: Version) -> dict[str, str]:
    """The path in `other` of each file of `one` that both have: by id; then, for the files without a partner, by path and
    content, by content, by the place it keeps in a moved folder, by path, by a name nothing else has, and for two notes
    by most of their lines. A private or hidden file pairs by its path alone."""
    partner_by_path: dict[str, str] = {}
    taken: set[str] = set()

    def is_in_two_skills(path: str, partner: str) -> bool:
        """Whether the two files belong to different skills: `build.py` of each is a file of its own. Two notes with the
        same id are one note, moved."""
        skill, partner_skill = skill_around(one, path), skill_around(other, partner)
        has_same_id = one.is_note(path) and other.is_note(partner) and one.ids.get(path, "") == other.ids.get(partner)
        return bool(skill and partner_skill) and path != partner and not has_same_id and partner_by_path.get(skill) != partner_skill

    def match(path: str, partner: str | None) -> None:
        if partner is not None and path not in partner_by_path and partner not in taken and not is_in_two_skills(path, partner):
            partner_by_path[path] = partner
            taken.add(partner)

    paths_of_other = other.paths_by_id()
    for note_id, paths in one.paths_by_id().items():
        partners = paths_of_other.get(note_id, [])
        if len(paths) == len(partners) == 1:
            match(paths[0], partners[0])
        elif note_text.OWN_ID.fullmatch(note_id) and partners:
            # A file copied by hand carries the id of the first one: the copy still in its place keeps it.
            in_place = sorted(set(paths) & set(partners))
            match(in_place[0] if in_place else min(paths), in_place[0] if in_place else min(partners))
    same_path_partner_by_path = {path: partner for path in one.files if (partner := other.path_like(path)) is not None}
    for path, partner in same_path_partner_by_path.items():
        if not one.is_open(path) or one.files[path].blob == other.files[partner].blob:
            match(path, partner)

    def open_files(version: Version, matched: Iterable[str]) -> list[str]:
        return [path for path in version.files.keys() - set(matched) if version.is_open(path)]

    def unique_matches(key: Callable[[Version, str], str]) -> dict[str, str]:
        left_paths_by_key: dict[str, list[str]] = {}
        right_paths_by_key: dict[str, list[str]] = {}
        for version, matched, paths_by_key in ((one, partner_by_path, left_paths_by_key),
                                                (other, taken, right_paths_by_key)):
            for path in open_files(version, matched):
                paths_by_key.setdefault(key(version, path), []).append(path)
        return {left_paths_by_key[shared][0]: right_paths_by_key[shared][0]
                for shared in left_paths_by_key.keys() & right_paths_by_key.keys() - {""}
                if len(left_paths_by_key[shared]) == len(right_paths_by_key[shared]) == 1}

    def follow_folders(partner_by_path_so_far: dict[str, str]) -> None:
        """A file with a namesake in another folder, such as `cover.png`, follows its own folder to the new place."""
        destination_by_folder = moved_folders(one, other, partner_by_path_so_far)
        open_partners = set(open_files(other, taken))
        for path in open_files(one, partner_by_path) if destination_by_folder else ():
            partner = other.path_like(joined(place(folder_of(path), destination_by_folder), name_of(path)))
            if partner in open_partners and not (one.ids.get(path) and other.ids.get(partner)):
                match(path, partner)

    empty = blob_id(b"")
    partner_by_content = unique_matches(
        lambda version, path: "" if version.files[path].blob == empty else version.files[path].blob)
    for path, partner in without_copies(partner_by_content, same_path_partner_by_path, partner_by_path).items():
        match(path, partner)
    follow_folders({**{path: partner for path, partner in same_path_partner_by_path.items() if partner not in taken},
                    **partner_by_path})
    for path, partner in same_path_partner_by_path.items():
        match(path, partner)
    # Two notes with different ids are different notes, even under one name.
    for path, partner in unique_matches(
            lambda version, path: "" if version.ids.get(path) else kb.comparable(name_of(kb.shown_path(path)))).items():
        match(path, partner)
    follow_folders(partner_by_path)
    for path, partner in similar_notes(one, [path for path in open_files(one, partner_by_path) if one.is_note(path)],
                                       other, [path for path in open_files(other, taken) if other.is_note(path)]):
        match(path, partner)
    # A skill found under its new name brings the files of its folder along.
    for path in open_files(one, partner_by_path):
        partner_skill = partner_by_path.get(skill_around(one, path), "")
        if kb.is_skill_file(partner_skill):
            match(path, other.path_like(joined(folder_of(partner_skill), path.split("/", 2)[2])))
    return partner_by_path


def skill_around(version: Version, path: str) -> str:
    """The `SKILL.md` of the skill whose folder holds this other file; "" for any other file."""
    path_parts = path.split("/")
    skill_file = "/".join([*path_parts[:2], kb.SKILL_FILE])
    is_in_skill = len(path_parts) > 2 and path != skill_file and kb.is_skill_file(skill_file) and skill_file in version.files
    return skill_file if is_in_skill else ""


def without_copies(partner_by_content: dict[str, str], same_path_partner_by_path: dict[str, str],
                   partner_by_path: dict[str, str]) -> dict[str, str]:
    """The pairs of files with the same content that are one file, moved. Where a path still holds a file with new content,
    the old content elsewhere is a copy: it is the moved file only when the file now at that path came from elsewhere too,
    as when two files swap names."""
    path_by_same_path_partner = {partner: path for path, partner in same_path_partner_by_path.items()}
    moved = dict(partner_by_content)
    while True:
        paired_paths, paired_partners = {*moved, *partner_by_path}, {*moved.values(), *partner_by_path.values()}
        copies = [path for path, partner in moved.items()
                  if same_path_partner_by_path.get(path, partner) not in paired_partners
                  or path_by_same_path_partner.get(partner, path) not in paired_paths]
        if not copies:
            return moved
        for path in copies:
            del moved[path]


def lacking_ids(notes: Iterable[str], id_by_path: dict[str, str], known_id_by_path: dict[str, str]) -> list[str]:
    """The notes without an id of their own: none at all, or the one of the note they were copied from. The copy at the
    path where the id was already known keeps it. Two notes with the same id in a form of the user's own keep it."""
    seen: set[str] = set()
    lacking = []
    for path in sorted(notes, key=lambda path: (known_id_by_path.get(path) != id_by_path.get(path), path)):
        note_id = id_by_path.get(path)
        if note_id and (note_id not in seen or not note_text.OWN_ID.fullmatch(note_id)):
            seen.add(note_id)
        else:
            lacking.append(path)
    return lacking


def similar_notes(one: Version, paths: list[str], other: Version, others: list[str]) -> list[tuple[str, str]]:
    """The pairs of notes that share most of their lines, the closest first."""
    if not paths or not others or len(paths) * len(others) > MAX_COMPARED_PAIRS:
        return []

    def lines(version: Version, path: str) -> Counter:
        return Counter(line.strip() for line in version.text(path).splitlines() if line.strip())

    def size(copies_by_line: Counter) -> int:
        return sum(len(line) * n_of_copies for line, n_of_copies in copies_by_line.items())

    lines_of_other = {path: lines(other, path) for path in others}
    found = []
    for path in paths:
        own_lines = lines(one, path)
        for partner, partner_lines in lines_of_other.items():
            if one.ids.get(path) and other.ids.get(partner):
                continue
            n_of_chars = max(size(own_lines), size(partner_lines))
            n_of_shared_chars = size(own_lines & partner_lines)
            if n_of_chars and n_of_shared_chars / n_of_chars > MIN_SHARED_LINES:
                found.append((n_of_shared_chars / n_of_chars, path, partner))
    return [(path, partner) for _, path, partner in sorted(found, key=lambda pair: (-pair[0], *pair[1:]))]


def moved_folders(one: Version, other: Version, partner_by_path: dict[str, str]) -> dict[str, str]:
    """The folders of `one` that `other` keeps elsewhere or under another name, and the ones whose files joined another
    folder: `other` lacks their path, or gave it to another moved folder. A folder inside a moved one follows it without an
    entry of its own."""
    matched, joined_folders = FolderPairing(one, other, partner_by_path).moves()
    return without_followers({**joined_folders, **matched, **renamed_skill_folders(partner_by_path)})


def matched_folders(one: Version, other: Version, partner_by_path: dict[str, str]) -> dict[str, str]:
    """The moved folders that are still the same folder in `other`. A folder whose files joined its parent folder, or a
    larger folder, is gone: its files moved one by one."""
    matched = FolderPairing(one, other, partner_by_path).moves()[0]
    return without_followers({**matched, **renamed_skill_folders(partner_by_path)})


def renamed_skill_folders(partner_by_path: dict[str, str]) -> dict[str, str]:
    """The new folder of each skill with another name, whatever files the folder holds: the name of a skill is its folder's."""
    return {folder_of(path): folder_of(partner) for path, partner in partner_by_path.items()
            if path != partner and kb.is_skill_file(path) and kb.is_skill_file(partner)}


class Overlap(NamedTuple):
    """What a folder of one version has in a folder of the other."""

    n_of_items: int
    n_of_own_files: int
    """The items that are files."""
    n_of_files: int
    """The files at any depth."""


class FolderPairing:
    """The same folder in two versions, told by its items: the files and the subfolders directly in it. A subfolder counts
    as one item, however many files it holds: one that moved on its own says no more about the folder it left than a note
    that moved. The match that covers the most items thus leaves the fewest of them to move one by one."""

    def __init__(self, one: Version, other: Version, partner_by_path: dict[str, str]) -> None:
        self.folders_of_one, self.folders_of_other = folders_with_files(one), folders_with_files(other)
        # The folder of the KB skills keeps its meaning: a note filed there says nothing about its earlier folder. The folder
        # of one skill is the skill's name, and changes with the note.
        n_of_files_by_folders = Counter(
            (folder_of(path), folder_of(partner)) for path, partner in partner_by_path.items()
            if all(is_under(path, folder) == is_under(partner, folder) for folder in (kb.SKILLS, kb.OLD_SKILLS))
            and not (path != partner and kb.is_skill_file(path)))
        self.n_of_items_by_folder = n_of_items_by_folder(folder_of(path) for path in partner_by_path)
        self.n_of_items_by_destination = n_of_items_by_folder(map(folder_of, partner_by_path.values()))
        self.n_of_items_in_place_by_folder = Counter(folder_of(subfolder) for subfolder in {
            subfolder for folder, destination in n_of_files_by_folders for subfolder in (folder, *parents(folder))
            if is_under(destination, folder_of(subfolder))})
        self.overlap_by_destination_by_folder: dict[str, dict[str, Overlap]] = {
            around: {} for folder, _ in n_of_files_by_folders for around in (folder, *parents(folder)) if around}
        for (folder, destination), n_of_files in n_of_files_by_folders.items():
            if is_under(destination, folder):
                self.n_of_items_in_place_by_folder[folder] += n_of_files
            self._add(folder, destination, Overlap(n_of_files, n_of_files, n_of_files))
        # The inner folders first: the place of a subfolder tells the one of the folder around it.
        for folder in sorted(self.overlap_by_destination_by_folder, key=lambda folder: -folder.count("/")):
            self._add_to_outer_folder(folder)

    def _add(self, folder: str, destination: str, part: Overlap) -> None:
        """Count a part of `folder` in `destination`: in the folder itself when it stayed anywhere inside."""
        if folder:
            overlap_by_destination = self.overlap_by_destination_by_folder[folder]
            destination = folder if is_under(destination, folder) else destination
            overlap_by_destination[destination] = Overlap(
                *map(sum, zip(overlap_by_destination.get(destination, Overlap(0, 0, 0)), part)))

    def _add_to_outer_folder(self, folder: str) -> None:
        overlap_by_destination = self.overlap_by_destination_by_folder[folder]
        n_of_files_by_outer_destination: Counter[str] = Counter()
        # A folder split evenly tells the place of the one around it only as far as its parts agree.
        for destination in best(self._rank_by_destination(folder)) or overlap_by_destination:
            outer_destination = self._outer_destination(folder, destination)
            if outer_destination is not None:
                n_of_files_by_outer_destination[outer_destination] += overlap_by_destination[destination].n_of_files
        for outer_destination in best(n_of_files_by_outer_destination):
            self._add(folder_of(folder), outer_destination, Overlap(1, 0, n_of_files_by_outer_destination[outer_destination]))

    def _outer_destination(self, folder: str, destination: str) -> str | None:
        """The folder that may be the one around `folder`, judging by the place of `folder`; None when it tells nothing.

        `Finance/Quant` in `Money/Quant` says that `Finance` became `Money`. `Finance/Quant` in `Money/Methods` says it only
        when `Finance` is gone and `Money` is new: otherwise `Quant` alone moved there."""
        outer, outer_destination = folder_of(folder), folder_of(destination)
        if is_under(destination, outer):
            return outer
        is_new = outer_destination and outer not in self.folders_of_other and outer_destination not in self.folders_of_one
        return outer_destination if name_of(folder) == name_of(destination) or is_new else None

    def _rank_by_destination(self, folder: str) -> dict[str, tuple[int, ...]]:
        """The folders of `other` that may be this one, each with its rank: at least half of the items of one of the two are
        in the other, and more of them than the destination kept from before. The one with more items in common comes
        first; then the one with the same name, the one in the same folder, the one with fewer items besides, the one with
        more files directly in it, the one with more files at any depth."""
        rank_by_destination = {}
        for destination, overlap in self.overlap_by_destination_by_folder[folder].items():
            n_of_items = self.n_of_items_by_folder[folder], self.n_of_items_by_destination[destination]
            is_same_folder = overlap.n_of_items * 2 >= min(n_of_items) \
                and overlap.n_of_items > self.n_of_items_in_place_by_folder[destination]
            if is_same_folder and destination and not is_under(folder, destination):
                rank_by_destination[destination] = (
                    overlap.n_of_items, name_of(folder) == name_of(destination), folder_of(folder) == folder_of(destination),
                    -sum(n_of_items), overlap.n_of_own_files, overlap.n_of_files)
        return rank_by_destination

    def moves(self) -> tuple[dict[str, str], dict[str, str]]:
        """The new place of each folder that is still the same one, and of each folder whose files joined another."""
        # Two equal candidates go in the order of their paths. With none chosen, the differences of the other files would
        # change as soon as the user takes one of them.
        ranked_pairs = sorted(
            ((rank, folder, destination) for folder in self.overlap_by_destination_by_folder
             for destination, rank in self._rank_by_destination(folder).items()),
            key=lambda pair: (*(-part for part in pair[0]), *sorted(pair[1:])))
        folders_in_place: set[str] = set()
        while True:
            folder_by_destination: dict[str, str] = {}
            matched: dict[str, str] = {}
            for _, folder, destination in ranked_pairs:
                if folder not in matched and folder not in folders_in_place and destination not in folder_by_destination:
                    matched[folder], folder_by_destination[destination] = destination, folder
            joined_folders = {folder: destination for folder in self.overlap_by_destination_by_folder
                              if folder not in matched and folder not in folders_in_place
                              and (destination := self._joined_folder(folder)) is not None}
            # A folder `other` still has at its path stayed there. When another moved folder took the path, as when two
            # folders swap names, the first folder moved too.
            replaced_folders = {
                destination for folder, destination in {**joined_folders, **matched}.items()
                if self.overlap_by_destination_by_folder[folder][destination].n_of_items
                > self.n_of_items_in_place_by_folder[destination]}
            newly_in_place = {folder for folder in (*matched, *joined_folders)
                              if folder in self.folders_of_other and folder not in replaced_folders}
            if not newly_in_place:
                return matched, joined_folders
            folders_in_place |= newly_in_place

    def _joined_folder(self, folder: str) -> str | None:
        """The folder that took most items of this one, its own files among them."""
        return next((destination for destination, overlap in self.overlap_by_destination_by_folder[folder].items()
                     if destination != folder and overlap.n_of_own_files
                     and overlap.n_of_items * 2 > self.n_of_items_by_folder[folder]), None)


def best(rank_by_name: Mapping[str, Any]) -> list[str]:
    """The name with the highest rank, alone in a list; none when several share it."""
    highest_rank = max(rank_by_name.values(), default=None)
    names = [name for name, rank in rank_by_name.items() if rank == highest_rank]
    return names if len(names) == 1 else []


def n_of_items_by_folder(folder_of_each_file: Iterable[str]) -> Counter[str]:
    """The number of files and subfolders directly in each folder."""
    n_of_files_by_folder = Counter(folder_of_each_file)
    subfolders = {around for folder in n_of_files_by_folder for around in (folder, *parents(folder)) if around}
    return n_of_files_by_folder + Counter(map(folder_of, subfolders))


def without_followers(destination_by_folder: dict[str, str]) -> dict[str, str]:
    """The moves without the folders that only followed a moved parent folder."""
    return {folder: destination for folder, destination in destination_by_folder.items()
            if place(folder, {outer: destination_by_folder[outer] for outer in parents(folder)
                              if outer in destination_by_folder}) != destination}


def folders_with_files(version: Version) -> set[str]:
    return {folder for path in version.files for folder in parents(path)}


def parents(path: str) -> list[str]:
    """The folders that hold the file, the nearest first."""
    folders = []
    while folder := folder_of(path):
        folders.append(folder)
        path = folder
    return folders


def place(folder: str, destination_by_folder: dict[str, str]) -> str:
    """The folder after the moves: the nearest moved folder around it decides."""
    for outer in (folder, *parents(folder)):
        if outer in destination_by_folder:
            destination = destination_by_folder[outer]
            return destination if folder == outer else joined(destination, folder[len(outer) + 1:])
    return folder


# ---------------------------------------------------------------------------------------------------------------------
# Links from one version to another.

class Translation:
    """The links of the notes of `source`, written so that they reach the same files in `target`: the version after a
    move or a rename, or the other side's."""

    def __init__(self, source: Version, target: Version, target_path_by_path: dict[str, str]) -> None:
        """`target_path_by_path` gives the place in `target` of each file of `source` it has."""
        self.source, self.target, self.target_path_by_path = source, target, target_path_by_path
        # The links that name none of these files reach the same place on both sides: the files that moved, and the ones
        # only one version has, since a namesake elsewhere may be reached in their place.
        shared = set(target_path_by_path.values())
        moved = [side for path, partner in target_path_by_path.items() if path != partner for side in (path, partner)]
        single = [*(path for path in source.files if path not in target_path_by_path),
                  *(path for path in target.files if path not in shared)]
        self.affected_names = {self.name_in_links(path) for path in (*moved, *single)}

    @staticmethod
    def name_in_links(path: str) -> str:
        return kb.comparable(name_of(link_name(path.strip())))

    def of(self, text: str, path: str, new_path: str) -> str:
        """The text of the note at `path` of the source, for `new_path` of the target. A link to a file the target lacks
        stays as written."""
        def renamed(written: str) -> str | None:
            if path == new_path and self.name_in_links(written) not in self.affected_names:
                return None
            reached = self.source.reached(written, path)
            destination = self.target_path_by_path.get(reached) if reached else None
            return self.target.link_to(destination, new_path, written) if destination else None

        return note_text.rewritten_links(text, renamed)
