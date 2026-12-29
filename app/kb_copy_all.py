"""The steps that bring every change of the agent into the user's knowledge base (KB) at once.

Copying the differences one by one rewrites the links of the whole KB at each move, and a move waits for the one that
frees its place. `CopyAll` works out the final place of every file first: when the user takes everything, the notes
then hold the agent's text as it is. The files the user alone has (private ones, the ones git ignores, the
differences they chose to leave) stay, inside their folder when the folder moves. Standard library only, Python 3.9 or
later.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Collection, Iterator
from pathlib import Path

import kb as kb_module
import kb_merge
import kb_version
import note_text
import page_data
from kb_compare import AI, MINE, Comparison
from kb_history import Move, OpenFolder, Step, Write, moves_at_once, text_of
from kb_version import File, Translation, Version, folder_of, joined, name_of

FINDER_SETTINGS = ".DS_Store"


class CopyAll:
    def __init__(self, root_by_side: dict[str, Path], comparison: Comparison, left_keys: Collection[str],
                 agent_paths: Collection[str]) -> None:
        """`left_keys` are the differences the user chose to leave, `agent_paths` the files the agent wrote, moved or
        deleted since the last version both sides shared."""
        self.root_by_side, self.comparison, self.left_keys = root_by_side, comparison, left_keys
        self.mine: Version = comparison.version_by_side[MINE]
        self.ai: Version = comparison.version_by_side[AI]
        moves = [*comparison.move_by_key.values(), *comparison.skill_moves]
        self.new_folder_by_folder = {move.mine: move.ai for move in moves if move.key not in left_keys}
        self.kept_folder_by_ai = {move.ai: move.mine for move in moves if move.key in left_keys}
        self.final_path_by_mine: dict[str, str] = {}
        self.final_path_by_ai: dict[str, str] = {}
        self.deleted_paths: list[str] = []
        self._place_files()
        # The comparison skips the hidden files. Of those only the notes and the instructions for agents
        # (`.claude/CLAUDE.md`) come along: the settings beside them can run programs, and stay the user's.
        self.agent_paths = agent_paths
        self.hidden_texts = [(path, *(text_of(root_by_side[side] / path) for side in (MINE, AI)))
                             for path in sorted(agent_paths) if kb_version.is_hidden(path) and path.endswith(".md")]
        self.deleted_paths += [path for path, mine_text, ai_text in self.hidden_texts
                               if ai_text is None and mine_text is not None]

    def _place_files(self) -> None:
        wanted: list[tuple[str, dict[str, str], str]] = []
        for pair in self.comparison.pair_by_key.values():
            is_kept = pair.key in self.left_keys or bool(pair.mine) and not self.mine.is_open(pair.mine)
            if pair.ai and not is_kept:
                # A folder the user keeps under its old name may have files of its own under the new one: they stay there.
                folder = folder_of(pair.ai) if pair.is_in_one_folder \
                    else kb_version.place(folder_of(pair.ai), self.kept_folder_by_ai)
                wanted.append((joined(folder, name_of(pair.ai)), self.final_path_by_ai, pair.ai))
            elif pair.mine and (is_kept or not pair.base):
                wanted.append((kb_version.place(pair.mine, self.new_folder_by_folder), self.final_path_by_mine, pair.mine))
            elif pair.mine:
                self.deleted_paths.append(pair.mine)
        taken: set[str] = set()
        # The user's own files choose first: another one that wants the same place takes a number.
        for final_path, final_path_by_path, path in sorted(wanted, key=lambda choice: choice[1] is self.final_path_by_ai):
            number, free_path = 1, final_path
            while kb_module.comparable(free_path) in taken:
                number += 1
                free_path = kb_merge.numbered(final_path, number)
            taken.add(kb_module.comparable(free_path))
            final_path_by_path[path] = free_path

    def _mine_path_of(self, ai_path: str) -> str | None:
        return self.comparison.pair_by_key[self.comparison.key_by_path_by_side[AI][ai_path]].mine

    def steps(self) -> list[Step]:
        final_by_path = dict(self.final_path_by_mine)
        new_paths = []
        for ai_path, final_path in self.final_path_by_ai.items():
            if mine_path := self._mine_path_of(ai_path):
                final_by_path[mine_path] = final_path
            else:
                new_paths.append(final_path)
        return [*self._moving_steps(final_by_path), *self._writing_steps(final_by_path, new_paths)]

    def _moving_steps(self, final_by_path: dict[str, str]) -> Iterator[Step]:
        kb, trash = self.root_by_side[MINE], page_data.HOME / "trash" / "kb" / uuid.uuid4().hex[:12]
        for path in self.deleted_paths:
            yield Move(kb / path, trash / path)
        new_path_by_path = {path: final_path for path, final_path in final_by_path.items() if path != final_path}
        yield from moves_at_once(kb, new_path_by_path, self._folder_steps(final_by_path, trash))

    def _folder_steps(self, final_by_path: dict[str, str], trash: Path) -> Iterator[Step]:
        """The folders the files left go to the trash, or take the new spelling of their name. The new ones open here, so
        that undo closes them."""
        kb = self.root_by_side[MINE]
        final_folders = {folder for path in (*final_by_path.values(), *self.final_path_by_ai.values())
                         for folder in kb_version.parents(path)}
        spelling_by_comparable = {kb_module.comparable(folder): folder for folder in final_folders}
        left_folders = sorted({folder for path in self.mine.files for folder in kb_version.parents(path)} - final_folders)
        for folder in left_folders:
            if any(outer in left_folders for outer in kb_version.parents(folder)):
                continue
            if new_spelling := spelling_by_comparable.get(kb_module.comparable(folder)):
                yield Move(kb / folder, kb / new_spelling)
            elif not self._holds_hidden_files(kb / folder):
                yield Move(kb / folder, trash / "folders" / folder)
        respelled_folders = {kb_module.comparable(folder) for folder in left_folders}
        hidden_folders = {folder for path, _, ai_text in self.hidden_texts if ai_text is not None
                          for folder in kb_version.parents(path)}
        for folder in sorted(final_folders | hidden_folders):
            if not (kb / folder).is_dir() and kb_module.comparable(folder) not in respelled_folders:
                yield OpenFolder(kb / folder)

    def _holds_hidden_files(self, folder: Path) -> bool:
        """Whether the folder still has files the KB screen never shows, of another program or of the user."""
        paths = [(Path(parent) / name).relative_to(self.root_by_side[MINE]).as_posix()
                 for parent, _, names in os.walk(folder) for name in names if name != FINDER_SETTINGS]
        return any(kb_version.is_hidden(path) and path not in self.agent_paths for path in paths)

    def _writing_steps(self, final_by_path: dict[str, str], new_paths: list[str]) -> Iterator[Step]:
        files = {final_path: File(kb_version.REGULAR_FILE, "") for final_path in (*final_by_path.values(), *new_paths)}
        final_version = Version(files, lambda _: {}, (), kb_version.place(self.mine.attachments, self.new_folder_by_folder))
        # The agent's links to a note the user left as it was reach the user's version of it.
        kept_path_by_ai = {pair.ai: self.final_path_by_mine[pair.mine] for pair in self.comparison.pair_by_key.values()
                           if pair.ai and pair.mine in self.final_path_by_mine}
        from_ai = Translation(self.ai, final_version, {**kept_path_by_ai, **self.final_path_by_ai})
        from_mine = Translation(self.mine, final_version, final_by_path)
        for path, final_path in self.final_path_by_mine.items():
            if path.endswith(".md"):
                text = self._mine_text(path)
                yield from self._write(final_path, text, from_mine.of(text, path, final_path))
        for path, mine_text, ai_text in self.hidden_texts:
            if ai_text is not None:
                yield from self._write(path, mine_text, ai_text)
        for path, final_path in self.final_path_by_ai.items():
            mine_path = self._mine_path_of(path)
            if self.ai.is_note(path):
                text = self.ai.text(path)
                if path.endswith(".md"):
                    text = note_text.fitted(final_path, from_ai.of(text, path, final_path), path)
                    text = self._with_users_links(text, mine_path or path, final_path, from_mine)
            elif mine_path and self.mine.files[mine_path].blob == self.ai.files[path].blob:
                continue
            else:
                text = text_of(self.root_by_side[AI] / path) or ""
            yield from self._write(final_path, self._mine_text(mine_path) if mine_path else None, text)

    def _with_users_links(self, text: str, mine_path: str, final_path: str, from_mine: Translation) -> str:
        """The text of the agent with each broken link led to the note it reaches in the user's KB: the agent can
        rename a note and leave its own links with the old name."""
        def renamed(written: str) -> str | None:
            mine_note = None if from_mine.target.reached(written, final_path) else self.mine.reached(written, mine_path)
            final_note = from_mine.target_path_by_path.get(mine_note or "")
            return from_mine.target.link_to(final_note, final_path, written) if final_note else None

        return note_text.rewritten_links(text, renamed)

    def _mine_text(self, path: str) -> str:
        """The text the change starts from. A private note follows its links too: its text stays between the disk and
        here."""
        return self.mine.text(path) if self.mine.is_note(path) else text_of(self.root_by_side[MINE] / path) or ""

    def _write(self, path: str, old_text: str | None, text: str) -> Iterator[Step]:
        if text != old_text:
            yield Write(self.root_by_side[MINE] / path, old_text, text)
