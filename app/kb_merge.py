"""Bring the user's latest knowledge base (KB) into the agent's, note by note.

Each note's id finds it in three versions: the last one both sides shared, the user's and the agent's. Its folder,
its name, each field of its frontmatter and each passage of its text then merge apart: a change of one side alone
stays, and where both changed the same thing the user's wins. The folders merge the same way, each in its parent folder
(`MergedFolders`). A note one side moved keeps the other side's edits, and the links follow it. Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, NamedTuple, Optional

import kb
import kb_version
import note_text
from kb_version import File, Version, folder_of, joined, name_of


class Trio(NamedTuple):
    """The paths of one file in the three versions, None where a version lacks it."""

    base: Optional[str]
    user: Optional[str]
    agent: Optional[str]


BASE, USER, AGENT = range(3)


class Merged:
    """The agent's next version: each file as one of the two sides has it, and the text of the notes written anew."""

    def __init__(self) -> None:
        self.files: dict[str, File] = {}
        self.text_by_path: dict[str, str] = {}


def merged(base: Version, user: Version, agent: Version) -> Merged:
    user_path_by_base = kb_version.paired(base, user)
    agent_path_by_base = kb_version.paired(base, agent)
    folders = MergedFolders(base, {USER: (user, user_path_by_base), AGENT: (agent, agent_path_by_base)})
    trios = [Trio(path, user_path_by_base.get(path), agent_path_by_base.get(path)) for path in base.files]
    trios += new_files(user, set(user_path_by_base.values()), agent, set(agent_path_by_base.values()))

    def merged_path(trio: Trio) -> str:
        side, version = (AGENT, agent) if trio.user is None else (USER, user)
        path = trio[side]
        if not version.is_open(path):
            return path
        if None in trio:
            return joined(folders.path(side, folder_of(path)), name_of(path))
        if skill_path := merged_skill_path(trio):
            return skill_path
        return joined(folders.path(*folders.parent(trio)), merged_name(trio))

    path_and_trio_pairs = [(merged_path(trio), trio) for trio in trios if is_kept(trio, base, user, agent)]
    return with_texts(settled(path_and_trio_pairs), (base, user, agent))


def new_files(user: Version, known_to_user: set[str], agent: Version, known_to_agent: set[str]) -> list[Trio]:
    """The files the shared version lacks, each with the other side's when both added it."""
    agent_path_by_user = {path: partner for path, partner in kb_version.paired(user, agent).items()
                          if path not in known_to_user and partner not in known_to_agent}
    added_by_both = {*known_to_agent, *agent_path_by_user.values()}
    return [*(Trio(None, path, agent_path_by_user.get(path)) for path in user.files if path not in known_to_user),
            *(Trio(None, None, path) for path in agent.files if path not in added_by_both)]


def is_kept(trio: Trio, base: Version, user: Version, agent: Version) -> bool:
    """Whether the file stays in the agent's version. One the user deleted goes, even with new edits of the agent; one
    the agent deleted comes back only when the user wrote in it since."""
    if trio.base is None:
        return True
    if trio.user is None:
        return False
    if trio.agent is not None:
        return True
    if user.files[trio.user].blob == base.files[trio.base].blob:
        return False
    return not user.is_note(trio.user) or not base.is_note(trio.base) \
        or own_words(user, trio.user) != own_words(base, trio.base)


def own_words(version: Version, path: str) -> list[str]:
    """The note's parts as a reader sees them: without the id, and with each link by its shown name."""
    text = version.text(path)
    return [note_text.without_links(str(note_text.part_of(path, text, part))) for part in note_text.PARTS]


def merged_name(trio: Trio) -> str:
    return name_of(trio.user if name_of(trio.user) != name_of(trio.base) else trio.agent)


def merged_skill_path(trio: Trio) -> str:
    """The path of a skill in the merged version: its folder is its name. "" for a note that is a skill on neither side.
    The user's rename wins, while a note of the user's that the agent made a skill stays one wherever the user keeps it."""
    base_is_skill, user_is_skill, agent_is_skill = map(kb.is_skill_file, trio)
    if not user_is_skill and not agent_is_skill:
        return ""
    return trio.user if trio.user != trio.base and (user_is_skill or base_is_skill) else trio.agent


class MergedFolders:
    """The path of each folder in the merged version. A folder merges like a note: its parent folder and its name apart, the
    user's where both sides changed the same one. A subfolder one side moved away thus stays where that side put it when the
    other side renames or moves the folder around it.

    A folder is named by a version (BASE, USER or AGENT) and its path there."""

    def __init__(self, base: Version, version_and_path_by_base: dict[int, tuple[Version, dict[str, str]]]) -> None:
        self.new_folder_by_base = {side: kb_version.moved_folders(base, version, path_by_base)
                                   for side, (version, path_by_base) in version_and_path_by_base.items()}
        self.base_by_new_folder = {
            side: {new_folder: folder for folder, new_folder in
                   kb_version.matched_folders(base, version, path_by_base).items()}
            for side, (version, path_by_base) in version_and_path_by_base.items()}
        # The agent's moves that would put a folder inside itself, as when each side moves one folder into the other's.
        self.ignored_moves: set[str] = set()
        while folder := next(filter(self._is_in_itself, self.new_folder_by_base[AGENT].keys() - self.ignored_moves), None):
            self.ignored_moves.add(folder)

    def path(self, side: int, folder: str) -> str:
        names = []
        while folder:
            side, folder, name = self._outer(side, folder)
            names.append(name)
        return "/".join(filter(None, reversed(names)))

    def parent(self, trio: Trio) -> tuple[int, str]:
        """The folder that holds, in the merged version, the file or the folder with these paths. One that only followed
        the folder around it made no move of its own."""
        for side in (USER, AGENT):
            if folder_of(trio[side]) != self._place(side, folder_of(trio.base)):
                return side, folder_of(trio[side])
        return BASE, folder_of(trio.base)

    def _outer(self, side: int, folder: str) -> tuple[int, str, str]:
        """The folder around this one in the merged version, and this one's name there. The name is empty when the two are
        one folder: the same one in another version, or the one its files joined."""
        if side != BASE:
            base_folder = self._base_folder(side, folder)
            return (side, folder_of(folder), name_of(folder)) if base_folder is None else (BASE, base_folder, "")
        followed_folder = joined(self._place(AGENT, folder_of(folder)), name_of(folder))
        trio = Trio(folder, self._place(USER, folder),
                    followed_folder if folder in self.ignored_moves else self._place(AGENT, folder))
        for side in (USER, AGENT):
            is_moved = folder in self.new_folder_by_base[side] and not (side == AGENT and folder in self.ignored_moves)
            if is_moved and self._base_folder(side, trio[side]) != folder:
                return side, trio[side], ""
        return *self.parent(trio), merged_name(trio)

    def _place(self, side: int, folder: str) -> str:
        """The path on one side of a folder of the shared version."""
        return kb_version.place(folder, self.new_folder_by_base[side])

    def _base_folder(self, side: int, folder: str) -> str | None:
        """The path in the shared version of a folder of one side; None for a new folder at the place of a moved one."""
        base_folder = kb_version.place(folder, self.base_by_new_folder[side])
        return base_folder if self._place(side, base_folder) == folder else None

    def _is_in_itself(self, folder: str) -> bool:
        passed: set[tuple[int, str]] = set()
        outer = (BASE, folder)
        while outer[1] and outer not in passed:
            passed.add(outer)
            outer = self._outer(*outer)[:2]
        return outer == (BASE, folder)


def settled(path_and_trio_pairs: list[tuple[str, Trio]]) -> dict[str, Trio]:
    """Each file at a path of its own. When two different files reach the same path, the user's keeps it and the
    agent's gets a number after its name."""
    trio_by_path: dict[str, Trio] = {}
    taken: set[str] = set()
    for path, trio in sorted(path_and_trio_pairs, key=lambda entry: (entry[1].user is None, entry[0])):
        free_path, number = path, 1
        while kb.comparable(free_path) in taken:
            number += 1
            free_path = numbered(path, number)
        taken.add(kb.comparable(free_path))
        trio_by_path[free_path] = trio
    return trio_by_path


def numbered(path: str, number: int) -> str:
    """The path with a number after the note's name: `Finance/Kelly 2.md`, `skills/create-website-2/SKILL.md`."""
    if kb.is_skill_file(path):
        return joined(f"{folder_of(path)}-{number}", name_of(path))
    stem, dot, suffix = name_of(path).rpartition(".")
    return joined(folder_of(path), f"{stem} {number}{dot}{suffix}" if stem else f"{suffix} {number}")


def with_texts(trio_by_path: dict[str, Trio], versions: tuple[Version, Version, Version]) -> Merged:
    merged_version = Merged()
    user = versions[USER]
    # The paths of the merged version alone, to write the links.
    names = Version({path: File("", "") for path in trio_by_path}, lambda _: {}, user.private_folders, user.attachments)
    translations = [
        kb_version.Translation(versions[side], names, {trio[side]: path for path, trio in trio_by_path.items()
                                                       if trio[side] is not None}) for side in (BASE, USER, AGENT)]

    def text_of(side: int, path: str) -> str | None:
        """The note at `path` of the merged version as one side has it, with its links and its form as the merged one wants
        them."""
        own_path = trio_by_path[path][side]
        if own_path is None or not versions[side].is_note(own_path):
            return None
        relinked_text = translations[side].of(versions[side].text(own_path), own_path, path)
        # The user's own name for a note stays out of its description: both sides then have the same one to compare.
        return note_text.fitted(path, relinked_text, own_path if kb.is_skill_file(own_path) else "")

    for path, trio in trio_by_path.items():
        base_file, user_file, agent_file = (
            None if own_path is None else version.files[own_path] for version, own_path in zip(versions, trio))
        is_user_unchanged = user_file is None or base_file is not None and user_file.blob == base_file.blob
        is_agent_unchanged = agent_file is None or base_file is not None and agent_file.blob == base_file.blob
        side = USER if is_agent_unchanged or agent_file == user_file else AGENT if is_user_unchanged else None
        merged_version.files[path] = agent_file if side == AGENT else user_file
        text = text_of(side or USER, path)
        if side is None and text is not None and (agent_text := text_of(AGENT, path)) is not None:
            merged_version.text_by_path[path] = merged_text(path, text_of(BASE, path) or "", text, agent_text)
        elif text is not None and text != versions[side or USER].text(trio[side or USER]):
            merged_version.text_by_path[path] = text
    return merged_version


def merged_text(path: str, base: str, user: str, agent: str) -> str:
    """The note with the changes of both sides: field by field in its frontmatter, passage by passage under it."""
    if user in (agent, base):
        return agent
    if agent == base:
        return user
    if note_text.is_html(path):
        return merged_lines(base, user, agent)
    split_notes = [note_text.split_fields(text) for text in (base, user, agent)]
    in_base, in_user, in_agent = (dict(fields) for fields, _ in split_notes)
    if [len(in_base), len(in_user), len(in_agent)] != [len(fields) for fields, _ in split_notes]:
        # A field written twice has no single value to merge.
        return merged_lines(base, user, agent)
    fields = []
    for key in [*in_agent, *(key for key in in_user if key not in in_agent)]:
        lines = in_agent.get(key) if in_user.get(key) == in_base.get(key) else in_user.get(key)
        if lines is not None:
            fields.append((key, lines))
    fields.sort(key=lambda field: field[0] != "id")
    return note_text.join_fields(fields, merged_lines(*(body for _, body in split_notes)))


def merged_words(base: str, user: str, agent: str) -> str:
    """The three-way merge of `merged_lines` on the words of a text, each on a line of its own."""
    # A line break becomes an empty line.
    word_lines = ["".join("\n" if word == "\n" else word + "\n" for word in WORD.findall(text)) for text in (base, user, agent)]
    return "".join(word or "\n" for word in merged_lines(*word_lines).split("\n")[:-1])


# A word, a space, a line break or a sign.
WORD = re.compile(r"\w+|\W")


def merged_typing(base: str, typed: str, on_disk: str) -> str:
    """A text the user is typing, with the edits another program made to its file meanwhile. The two edits of one line join
    word by word, and the user's word wins where both changed the same one."""
    return merged_lines(base, typed, on_disk, join_changes=merged_words)


def users_lines(base: str, user: str, agent: str) -> str:
    return user


def merged_lines(base: str, user: str, agent: str, join_changes: Callable[[str, str, str], str] = users_lines) -> str:
    """git's three-way merge of a text. The lines one side only added stay, and `join_changes` gives the lines both sides
    changed: the user's by default."""
    if user in (agent, base):
        return agent
    if agent == base:
        return user
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / name for name in ("user", "base", "agent")]
        for file, text in zip(files, (user, base, agent)):
            # Without its line end, the last line would differ from the same line with one.
            file.write_bytes((text if not text or text.endswith("\n") else text + "\n").encode())
        completed = subprocess.run(["git", "merge-file", "-p", "--diff3", f"--marker-size={MARKER_SIZE}", *map(str, files)],
                                   capture_output=True)
    if not 0 <= completed.returncode <= 127:
        raise kb.Invalid("git failed to merge the two versions.")
    text = CONFLICT.sub(lambda conflict: settled_lines(*conflict.group("base", "user", "agent"), join_changes),
                        completed.stdout.decode())
    return text if user.endswith("\n") else text.removesuffix("\n")


# Longer than any line of `<`, `|`, `=` or `>` in a note.
MARKER_SIZE = 60
CONFLICT = re.compile("^<{%d}[^\n]*\n(?P<user>.*?)^\\|{%d}[^\n]*\n(?P<base>.*?)^={%d}\n(?P<agent>.*?)^>{%d}[^\n]*\n"
                      % ((MARKER_SIZE,) * 4), re.MULTILINE | re.DOTALL)


def settled_lines(base: str, user: str, agent: str, join_changes: Callable[[str, str, str], str]) -> str:
    """The lines of a conflict: the changed lines of one side, with the lines the other side added before or after."""
    if user.startswith(agent) or user.endswith(agent):
        return user
    if user and (agent.startswith(user) or agent.endswith(user)):
        return agent
    for changed, extended in ((user, agent), (agent, user)):
        if extended.startswith(base):
            return changed + extended[len(base):]
        if extended.endswith(base):
            return extended[:len(extended) - len(base)] + changed
    return join_changes(base, user, agent)


def with_ids(merged_version: Merged, user: Version, agent: Version) -> None:
    """Give an id to each note of the merged version that lacks one of its own."""
    text_by_blob = {version.files[path].blob: version.text(path) for version in (user, agent) for path in version.notes}
    text_by_path = {path: merged_version.text_by_path.get(path, text_by_blob.get(file.blob))
                    for path, file in merged_version.files.items()
                    if path.casefold().endswith(kb_version.NOTE_SUFFIXES) and user.is_open(path)}
    id_by_path = {path: note_text.id_of(path, text) for path, text in text_by_path.items()}
    for path in kb_version.lacking_ids(text_by_path, id_by_path, agent.ids):
        merged_version.text_by_path[path] = note_text.with_id(path, text_by_path[path], note_text.new_id())
