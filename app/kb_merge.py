"""Bring the user's latest knowledge base (KB) into the agent's, note by note.

Each note's id finds it in three versions: the last one both sides shared, the user's and the agent's. Its folder,
its name, each field of its frontmatter and each passage of its text then merge apart: a change of one side alone
stays, and where both changed the same thing the user's wins. A note one side moved keeps the other side's edits, and
the links follow it. Standard library only, Python 3.9 or later.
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
    user_folder_by_base = kb_version.moved_folders(base, user, user_path_by_base)
    agent_folder_by_base = kb_version.moved_folders(base, agent, agent_path_by_base)
    trios = [Trio(path, user_path_by_base.get(path), agent_path_by_base.get(path)) for path in base.files]
    trios += new_files(user, set(user_path_by_base.values()), agent, set(agent_path_by_base.values()))

    def merged_path(trio: Trio) -> str:
        if trio.user is None:
            folder = kb_version.place(folder_of(trio.agent), user_folder_by_base)
            return joined(folder, name_of(trio.agent)) if agent.is_open(trio.agent) else trio.agent
        if trio.agent is None:
            folder = kb_version.place(folder_of(trio.user), agent_folder_by_base)
            return joined(folder, name_of(trio.user)) if user.is_open(trio.user) else trio.user
        if trio.base is None or not user.is_open(trio.user):
            return trio.user
        folder = merged_folder(*map(folder_of, trio), user_folder_by_base, agent_folder_by_base)
        return joined(folder, name_of(trio.user if name_of(trio.user) != name_of(trio.base) else trio.agent))

    path_and_trio_pairs = [(merged_path(trio), trio) for trio in trios if is_kept(trio, base, user, agent)]
    return with_texts(settled(path_and_trio_pairs), (base, user, agent))


def new_files(user: Version, known_to_user: set[str], agent: Version, known_to_agent: set[str]) -> list[Trio]:
    """The files the shared version lacks, each with the other side's when both added it."""
    of_user = without(user, known_to_user)
    of_agent = without(agent, known_to_agent)
    agent_path_by_user = kb_version.paired(of_user, of_agent)
    added_by_both = set(agent_path_by_user.values())
    return [*(Trio(None, path, agent_path_by_user.get(path)) for path in of_user.files),
            *(Trio(None, None, path) for path in of_agent.files if path not in added_by_both)]


def without(version: Version, paths: set[str]) -> Version:
    return Version({path: file for path, file in version.files.items() if path not in paths}, version.contents,
                   version.private_folders, version.attachments)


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


def merged_folder(base: str, user: str, agent: str, user_folder_by_base: dict[str, str],
                  agent_folder_by_base: dict[str, str]) -> str:
    """The note's folder after both sides' moves. A note that only followed its folder made no move of its own, so it
    also follows the other side's move of that folder."""
    if user != kb_version.place(base, user_folder_by_base):
        return kb_version.place(user, agent_folder_by_base)
    if agent != kb_version.place(base, agent_folder_by_base):
        return kb_version.place(agent, user_folder_by_base)
    return user if user != base else agent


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
    """The path with a number after the file's name: `Finance/Kelly 2.md`."""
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
        """The note at `path` of the merged version as one side has it, with its links written for the merged one."""
        own_path = trio_by_path[path][side]
        if own_path is None or not versions[side].is_note(own_path):
            return None
        return translations[side].of(versions[side].text(own_path), own_path, path)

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
