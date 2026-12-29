"""Compare the user's knowledge base (KB) with the agent's version of it, file by file.

A `Pair` is one file of the KB: the user's version of it, the agent's, or both, paired by id. Its differences have a
kind, so the user looks at a new sentence before a renamed link, and an author: the side that changed the file since
the last version both sides shared. A side that gives a file or a folder another name renames it, and a side that puts
it in another folder moves it. A renamed or moved folder counts as one difference, however many notes it holds. Standard
library only, Python 3.9 or later.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

import kb as kb_module
import kb_version
import note_text
from kb_version import Version, folder_of, is_under, name_of

MINE, AI, BASE = "mine", "ai", "base"
SIDES = (MINE, AI)
# The kinds in the order that matters to the reader: words first, the fields that serve the search last.
KINDS = ("text", "single", "name", "folder", "links", "index")
PLACE_KINDS = ("name", "folder")
KIND_BY_PART = {"body": "text", **{part: "index" for part in note_text.INDEX_PARTS}}


def other(side: str) -> str:
    return AI if side == MINE else MINE


@dataclass(frozen=True)
class Pair:
    key: str
    mine: Optional[str] = None
    ai: Optional[str] = None
    base: Optional[str] = None

    def path(self, side: str) -> str | None:
        return getattr(self, side)

    @property
    def any_path(self) -> str:
        return self.mine or self.ai or ""

    @property
    def is_in_one_folder(self) -> bool:
        """Whether both sides keep the file in a folder with the same path."""
        return bool(self.mine and self.ai) and folder_of(self.mine) == folder_of(self.ai)


@dataclass(frozen=True)
class FolderMove:
    """A folder the two sides keep under different names, in different folders, or both."""

    key: str
    mine: str
    ai: str
    pairs: tuple[Pair, ...]

    def path(self, side: str) -> str:
        return getattr(self, side)


class Comparison:
    def __init__(self, mine: Version, ai: Version | None, base: Version | None) -> None:
        self.version_by_side: dict[str, Version | None] = {MINE: mine, AI: ai, BASE: base}
        self.ai_path_by_mine = kb_version.paired(mine, ai) if ai else {}
        base_path_by_mine = kb_version.paired(mine, base) if base else {}
        base_path_by_ai = kb_version.paired(ai, base) if ai and base else {}
        self.pair_by_key = {pair.key: pair for pair in self._pairs(base_path_by_mine, base_path_by_ai)}
        self.key_by_path_by_side = {
            side: {path: pair.key for pair in self.pair_by_key.values() if (path := pair.path(side))}
            for side in (*SIDES, BASE)}
        self.ai_folder_by_mine = kb_version.matched_folders(mine, ai, self.ai_path_by_mine) if ai else {}
        self.mine_folder_by_ai = {ai_folder: folder for folder, ai_folder in self.ai_folder_by_mine.items()}
        self.base_folder_by_folder_by_side = {
            MINE: base_folder_by_folder(mine, base, base_path_by_mine) if base else {},
            AI: base_folder_by_folder(ai, base, base_path_by_ai) if ai and base else {}}
        self._part_texts: dict[tuple[str, str], dict[str, str]] = {}
        # The rename of a skill is a difference of its note: the folder's move has the note's key, and stays out of the list.
        self.skill_moves = [FolderMove(pair.key, folder_of(pair.mine), folder_of(pair.ai), ()) for pair in self.pair_by_key.values()
                            if pair.mine and pair.ai and pair.mine != pair.ai
                            and kb_module.is_skill_file(pair.mine) and kb_module.is_skill_file(pair.ai)]
        self.move_by_key = {move.key: move for move in self._moves()}
        self.kinds_by_key = {**{key: self._kinds(pair) for key, pair in self.pair_by_key.items()},
                             **{key: self._place_kinds(move) for key, move in self.move_by_key.items()}}

    def _pairs(self, base_path_by_mine: dict[str, str], base_path_by_ai: dict[str, str]) -> list[Pair]:
        mine, ai = self.version_by_side[MINE], self.version_by_side[AI]
        mine_path_by_id, ai_path_by_id = own_paths_by_id(mine), own_paths_by_id(ai) if ai else {}

        def key_of(version: Version, path: str, path_by_id: dict[str, str]) -> str:
            note_id = version.ids.get(path) if version.is_note(path) else None
            return note_id if note_id and path_by_id.get(note_id) == path else f"path:{path}"

        pairs = [Pair(key_of(mine, path, mine_path_by_id), path, self.ai_path_by_mine.get(path),
                      base_path_by_mine.get(path)) for path in mine.files]
        if ai:
            paired_ai_paths = set(self.ai_path_by_mine.values())
            mine_keys = {pair.key for pair in pairs}
            for path in ai.files:
                # The agent's copy hides the private files, so one it still has says nothing about the user's.
                if path in paired_ai_paths or not ai.is_open(path):
                    continue
                key = key_of(ai, path, ai_path_by_id)
                pairs.append(Pair(f"ai:{path}" if key in mine_keys else key, None, path, base_path_by_ai.get(path)))
        return pairs

    def _moves(self) -> list[FolderMove]:
        moves = []
        renamed_skill_folders = {move.mine for move in self.skill_moves}
        for folder, ai_folder in self.ai_folder_by_mine.items():
            if folder in renamed_skill_folders:
                continue
            pairs_in_folder = tuple(pair for pair in self.pair_by_key.values()
                                    if pair.mine and pair.ai and is_under(folder_of(pair.mine), folder)
                                    and is_under(folder_of(pair.ai), ai_folder))
            moves.append(FolderMove(f"folder:{folder}", folder, ai_folder, pairs_in_folder))
        return moves

    def part_texts(self, side: str, path: str) -> dict[str, str]:
        """The parts of a note with the key of the linked pair in each link: two links to the same note read the same,
        under any name."""
        if (side, path) not in self._part_texts:
            def key_reached(written: str) -> str:
                pair = self._shared_pair_reached(side, path, written)
                if pair:
                    return f"@{pair.key}"
                reached_path = self.version_by_side[side].reached(written, path)
                if not reached_path and side == AI and (pair_meant := self._pair_under_old_name(path, written)):
                    return f"@{pair_meant.key}"
                shown_path = kb_module.shown_path(reached_path) if reached_path else written.strip()
                return kb_module.comparable(name_of(kb_version.link_name(shown_path)))

            text_with_keys = note_text.rewritten_links(self.version_by_side[side].text(path), key_reached)
            self._part_texts[side, path] = {part: str(note_text.part_of(path, text_with_keys, part)).strip()
                                            for part in note_text.PARTS}
        return self._part_texts[side, path]

    def _shared_pair_reached(self, side: str, path: str, written: str) -> Pair | None:
        """The file both sides have that a link of the note at `path` reaches."""
        reached_path = self.version_by_side[side].reached(written, path)
        pair = self.pair_by_key.get(self.key_by_path_by_side[side].get(reached_path or "", ""))
        return pair if pair and pair.mine and pair.ai else None

    def _pair_under_old_name(self, ai_path: str, written: str) -> Pair | None:
        """The file a broken link of the agent's note means: the agent renamed it and left the link with the user's name. The
        repair of the link (`ai_copy.repair_links`) then changes nothing to compare."""
        mine_path = self.pair_by_key[self.key_by_path_by_side[AI][ai_path]].mine or ai_path
        return self._shared_pair_reached(MINE, mine_path, written)

    def _words(self, side: str, path: str) -> str:
        """The words of a note's body as they read without links: a linked note has the user's name for it."""
        def name_reached(written: str) -> str | None:
            pair = self._shared_pair_reached(side, path, written)
            return kb_version.link_name(name_of(kb_module.shown_path(pair.mine))) if pair else None

        renamed_text = note_text.rewritten_links(self.version_by_side[side].text(path), name_reached)
        return note_text.without_links(str(note_text.part_of(path, renamed_text, "body")))

    def folder_on(self, side: str, folder: str) -> str:
        """The place on `side` of a folder of the other side, after the moves of the folders around it."""
        return kb_version.place(folder, self.ai_folder_by_mine if side == AI else self.mine_folder_by_ai)

    def _kinds(self, pair: Pair) -> tuple[str, ...]:
        mine, ai = self.version_by_side[MINE], self.version_by_side[AI]
        if ai is None or not mine.is_open(pair.any_path):
            return ()
        if not pair.mine or not pair.ai:
            return ("single",)
        kinds = set()
        if mine.files[pair.mine].blob != ai.files[pair.ai].blob:
            if not mine.is_note(pair.mine):
                kinds.add("text")
            elif mine.text(pair.mine) != ai.text(pair.ai):
                kinds.update(self._note_kinds(pair))
        kinds.update(self._place_kinds(pair))
        return tuple(kind for kind in KINDS if kind in kinds)

    def _place_kinds(self, versions: Pair | FolderMove) -> tuple[str, ...]:
        """`name` for a file or a folder with another name, `folder` for one in another folder. A file whose folder was
        renamed or moved is still in the same folder."""
        mine_path, ai_path = kb_module.shown_path(versions.mine), kb_module.shown_path(versions.ai)
        is_renamed = name_of(mine_path) != name_of(ai_path)
        is_moved = self.folder_on(AI, folder_of(mine_path)) != folder_of(ai_path)
        return tuple(kind for kind, is_different in zip(PLACE_KINDS, (is_renamed, is_moved)) if is_different)

    def _note_kinds(self, pair: Pair) -> set[str]:
        mine_parts, ai_parts = self.part_texts(MINE, pair.mine), self.part_texts(AI, pair.ai)
        kinds = {KIND_BY_PART[part] for part in note_text.PARTS if mine_parts[part] != ai_parts[part]}
        if "text" in kinds and self._words(MINE, pair.mine) == self._words(AI, pair.ai):
            kinds = kinds - {"text"} | {"links"}
        return kinds

    def author(self, key: str, kind: str) -> str:
        """The side that made the difference; `both` when each side did, or when the two never shared the file."""
        if key in self.move_by_key:
            move = self.move_by_key[key]
            base_folder = self._base_folder_of(move)
            return self._author_of_place(move, base_folder, kind) if base_folder else "both"
        pair = self.pair_by_key[key]
        if kind == "single":
            holder = MINE if pair.mine else AI
            return other(holder) if pair.base else holder
        if pair.base is None:
            return "both"
        if kind in PLACE_KINDS:
            return self._author_of_place(pair, pair.base, kind)
        changed_sides = [side for side in SIDES if self._is_changed(pair, side, kind)]
        return changed_sides[0] if len(changed_sides) == 1 else "both"

    def _base_folder_of(self, move: FolderMove) -> str:
        """The path of a moved folder in the last version both sides shared; "" when it is new, or when the two sides
        took it from different folders."""
        base_folders = {kb_version.place(move.path(side), self.base_folder_by_folder_by_side[side]) for side in SIDES}
        base_version = self.version_by_side[BASE]
        if base_version is None or len(base_folders) > 1:
            return ""
        [base_folder] = base_folders
        return base_folder if base_folder in kb_version.folders_with_files(base_version) else ""

    def _author_of_place(self, versions: Pair | FolderMove, base_path: str, kind: str) -> str:
        """The side that renamed the file or the folder, or moved it, since the shared version."""
        base_path = kb_module.shown_path(base_path)
        path_by_side = {side: kb_module.shown_path(versions.path(side)) for side in SIDES}
        if kind == "name":
            changed_sides = [side for side, path in path_by_side.items() if name_of(path) != name_of(base_path)]
        else:
            folder_by_side = {side: folder_of(path) for side, path in path_by_side.items()}
            # A side that renamed the folder around the file left the file in it.
            changed_sides = [side for side, folder in folder_by_side.items() if folder_of(base_path)
                             != kb_version.place(folder, self.base_folder_by_folder_by_side[side])] \
                or [side for side, folder in folder_by_side.items() if folder != folder_of(base_path)]
        return changed_sides[0] if len(changed_sides) == 1 else "both"

    def _is_changed(self, pair: Pair, side: str, kind: str) -> bool:
        """Whether the side changed the file's content, in the parts the kind of difference covers, since the shared
        version."""
        path, version, base = pair.path(side), self.version_by_side[side], self.version_by_side[BASE]
        if not base.is_note(pair.base) or not version.is_note(path):
            return version.files[path].blob != base.files[pair.base].blob
        side_parts, base_parts = self.part_texts(side, path), self.part_texts(BASE, pair.base)
        covered_parts = ("body",) if kind in ("text", "links") else note_text.INDEX_PARTS
        return any(side_parts[part] != base_parts[part] for part in covered_parts)

    def signature(self, key: str) -> str:
        """A digest of the two versions of a difference: a difference the user left stays hidden while its digest stays
        the same."""
        if key in self.move_by_key:
            sides: list[object] = [self.move_by_key[key].mine, self.move_by_key[key].ai]
        else:
            pair = self.pair_by_key[key]
            sides = [self._content(side, path) if (path := pair.path(side)) else None for side in SIDES]
        encoded_sides = json.dumps(sides, ensure_ascii=False).encode("utf-8", "surrogateescape")
        return hashlib.sha256(encoded_sides).hexdigest()[:16]

    def _content(self, side: str, path: str) -> list[object]:
        version = self.version_by_side[side]
        return [path, self.part_texts(side, path) if version.is_note(path) else version.files[path].blob]

    def linking_paths(self, side: str, path: str) -> list[str]:
        """The notes of this side that link the file at `path`."""
        version = self.version_by_side[side]
        name = kb_module.comparable(name_of(kb_version.link_name(path)))
        paths = []
        for note in version.notes:
            if note == path or note_text.is_html(note) or name not in kb_module.comparable(version.text(note)):
                continue
            namesake_targets = [target for target in note_text.link_targets(version.text(note))
                                if kb_module.comparable(name_of(kb_version.link_name(target))) == name]
            if any(version.reached(target, note) == path for target in namesake_targets):
                paths.append(note)
        return paths


def base_folder_by_folder(version: Version, base: Version, base_path_by_path: dict[str, str]) -> dict[str, str]:
    """The folder of the shared version behind each folder this side renamed or moved. The match runs both ways: a folder
    counts as moved when either version lacks the other's path."""
    path_by_base_path = {base_path: path for path, base_path in base_path_by_path.items()}
    folder_by_base_folder = kb_version.matched_folders(base, version, path_by_base_path)
    return {**kb_version.matched_folders(version, base, base_path_by_path),
            **{folder: base_folder for base_folder, folder in folder_by_base_folder.items()}}


def own_paths_by_id(version: Version) -> dict[str, str]:
    """The note of each id, without the ids two notes share."""
    return {note_id: paths[0] for note_id, paths in version.paths_by_id().items() if len(paths) == 1}
