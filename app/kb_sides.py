"""The knowledge base (KB) screen's work: read the user's notes and the agent's side by side, and change either.

`KBSides` compares the two folders on the disk (`kb_compare`) and runs each change of the user as a step of an undo
history (`kb_history`). A change on the agent's side becomes a commit on its branch at once, since the agent starts
its next piece of work from there; one on the user's side waits for the backup (`kb_backup`). Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import base64
import binascii
import datetime
import itertools
import json
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Collection, Iterable
from pathlib import Path

import ai_copy
import corrections
import kb as kb_module
import kb_comments
import kb_edits
import kb_ids
import kb_merge
import kb_text_search
import kb_version
import note_text
import page_data
from kb_compare import AI, MINE, PLACE_KINDS, SIDES, Comparison, FolderMove, Pair, other
from kb_copy_all import CopyAll
from kb_history import Change, CloseFolder, History, MakeFolder, Move, OpenFolder, Step, Write, moves_at_once, text_of
from kb_version import File, Translation, Version, folder_of, is_under, joined, name_of, stored_path

LEFT = Path(".kulmine") / "left-different.json"
FOLDER_PREFIX = "folder:"
DRAFT_PREFIX = "draft:"
PARTS_BY_KIND = {"text": ("body",), "links": ("body",), "index": note_text.INDEX_PARTS}
# The names the KB screen shows.
NAME_BY_KIND = {"text": "text", "links": "links", "index": "properties"}
NAME_BY_PART = {"properties": "other properties", "body": "text"}
NAME_OF_SIDE = {MINE: "My KB", AI: "AI KB"}
SUFFIX_BY_PASTED_TYPE = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp",
                         "image/svg+xml": ".svg", "image/avif": ".avif", "application/pdf": ".pdf", "text/html": ".html"}
MAX_MATCHES = 40
SNIPPET_CHARS = 160
LOCK_TRIES = 15
N_OF_SAVES_BEFORE_REFUSAL = 3


def stem_of(path: str) -> str:
    """The name the user reads: a note without its extension, any other file with it, a KB skill by its skill's name."""
    name = name_of(kb_module.shown_path(path))
    return name.rpartition(".")[0] if name.casefold().endswith(kb_version.NOTE_SUFFIXES) else name


def suffix_of(path: str) -> str:
    _, dot, suffix = name_of(path).rpartition(".")
    return dot + suffix if dot else ""


def n_of_files_under(version: Version, folder: str) -> int:
    return sum(is_under(path, folder) for path in version.files)


def holds_skills(version: Version) -> bool:
    return any(map(kb_module.is_skill_file, version.files))


def note_path_on(version: Version, path: str) -> str:
    """The path of a note the user puts at `path`: beside the skills of the KB it is one of them. A folder with the same name
    and no skill in it is the user's own."""
    return stored_path(path) if holds_skills(version) and path.endswith(".md") else path


def shown_folders(version: Version) -> list[str]:
    """The folders the user reads in the tree: the folder of a skill counts once it holds another file."""
    skill_folders = {folder_of(path) for path in version.files if kb_module.is_skill_file(path)}
    folders_of_notes = {folder for folder in skill_folders if n_of_files_under(version, folder) == 1}
    return sorted(folder for folder in version.folders if folder not in folders_of_notes)


class Draft:
    """The steps of one change on one side, worked out on a copy of its version so that each builds on the one before."""

    def __init__(self, root: Path, version: Version) -> None:
        self.root, self.version = root, version
        self.contents_of_side = version.contents
        self.steps: list[Step] = []
        self.text_by_path: dict[str, str] = {}
        # Still on the disk while the change is worked out, and free for another folder.
        self.left_folders: set[str] = set()

    def text(self, path: str) -> str:
        if path not in self.text_by_path:
            # The user's own change follows a link inside a private note too: the text stays between the disk and here.
            self.text_by_path[path] = self.version.text(path) if self.version.is_note(path) \
                else text_of(self.root / path) or ""
        return self.text_by_path[path]

    def write(self, path: str, text: str) -> None:
        old_text = self.text(path) if path in self.version.files else None
        if text == old_text:
            return
        if old_text is None:
            # The undo closes the folders the file opened.
            self.steps += [OpenFolder(self.root / folder) for folder in reversed(kb_version.parents(path))
                           if not (self.root / folder).is_dir()]
        self.steps.append(Write(self.root / path, old_text, text))
        self.text_by_path[path] = text
        if old_text is None:
            self._replace_files({**self.version.files, path: File(kb_version.REGULAR_FILE, DRAFT_PREFIX + path)})

    def _replace_files(self, files: dict[str, File]) -> None:
        self.version = Version(files, self._contents, self.version.private_folders, self.version.attachments)

    def _contents(self, blobs: Iterable[str]) -> dict[str, bytes]:
        """The content of the files as the side has them. A file of this draft has none here: `text` holds it."""
        blobs = set(blobs)
        drafted_blobs = {blob for blob in blobs if blob.startswith(DRAFT_PREFIX)}
        return {**self.contents_of_side(blobs - drafted_blobs), **dict.fromkeys(drafted_blobs, b"")}

    def free_path(self, path: str) -> str:
        """`path`, with a number after the name when a file is already there."""
        number, candidate = 1, path
        while self.version.path_like(candidate):
            number += 1
            candidate = kb_merge.numbered(path, number)
        return candidate

    def move(self, new_path_by_path: dict[str, str], new_folder_by_folder: dict[str, str] | None = None) -> int:
        """Move files, or whole folders with everything in them, and rewrite the links that name them. A note that becomes a
        skill, or stops being one, takes the form of its new place. Returns the number of notes with a rewritten link."""
        old_version = self.version
        files = {new_path_by_path.get(path, path): file for path, file in old_version.files.items()}
        texts_before = {path: self.text(path) for path in self._linking_paths(new_path_by_path)}
        new_place_by_place = new_folder_by_folder or dict(sorted(new_path_by_path.items()))
        if new_folder_by_folder:
            self.left_folders = (self.left_folders | new_folder_by_folder.keys()) - set(new_folder_by_folder.values())
        if new_place_by_place.keys() & set(new_place_by_place.values()):
            self.steps += moves_at_once(self.root, new_place_by_place)
        else:
            self.steps += [Move(self.root / path, self.root / new_path) for path, new_path in new_place_by_place.items()]
        if not new_folder_by_folder:
            # The folder of a skill comes and goes with it.
            opened_folders, left_folders = ({folder_of(path) for path in paths if kb_module.is_skill_file(path)}
                                            for paths in (new_path_by_path.values(), new_path_by_path))
            self.steps = [*(OpenFolder(self.root / folder) for folder in sorted(opened_folders)), *self.steps,
                          *(CloseFolder(self.root / folder) for folder in sorted(left_folders - opened_folders))]
        self._replace_files(files)
        self.text_by_path = {new_path_by_path.get(path, path): text for path, text in self.text_by_path.items()}
        final_path_by_path = {path: new_path_by_path.get(path, path) for path in old_version.files}
        translation = Translation(old_version, self.version, final_path_by_path)
        n_of_relinked_notes = 0
        for path, text in texts_before.items():
            final_path = final_path_by_path[path]
            relinked_text = translation.of(text, path, final_path)
            n_of_relinked_notes += relinked_text != text
            self.write(final_path, note_text.fitted(final_path, relinked_text, path) if final_path != path else relinked_text)
        return n_of_relinked_notes

    def _linking_paths(self, new_path_by_path: dict[str, str]) -> list[str]:
        """The notes that may link a moved file: each moved note, and the ones that hold the name of one."""
        names = {kb_module.comparable(name_of(kb_version.link_name(path))) for path in new_path_by_path}
        markdown_paths = [path for path in self.version.files
                          if path.endswith(".md") and not kb_version.is_hidden(path)]

        def names_one(path: str) -> bool:
            comparable_text = kb_module.comparable(self.text(path))
            return any(name in comparable_text for name in names)

        return [path for path in markdown_paths if path in new_path_by_path or names_one(path)]

    def delete(self, path: str) -> None:
        """Move a file or a folder to the app's trash, out of the KB and of its git history. The last file of a
        skill takes the skill's folder along."""
        if kb_module.is_skill_file(path) and n_of_files_under(self.version, folder_of(path)) == 1:
            path = folder_of(path)
        trash = page_data.HOME / "trash" / "kb" / uuid.uuid4().hex[:12]
        self.steps.append(Move(self.root / path, trash / name_of(path)))
        self._replace_files({name: file for name, file in self.version.files.items() if not is_under(name, path)})


class KBSides:
    def __init__(self, kb: Path) -> None:
        self.kb = kb
        self.root_by_side = {MINE: kb, AI: ai_copy.copy_path(kb)}
        self.cache_by_side = {side: kb_version.DiskCache() for side in SIDES}
        self.history = History()
        self.lock = threading.RLock()
        self._base: tuple[tuple, Version | None] = ((), None)
        self._comparison: tuple[tuple, Comparison] | None = None
        self._state: tuple[tuple, dict] | None = None
        self.sync_error = ""

    # ---- Reading the two sides.
    @property
    def has_agent(self) -> bool:
        return (self.root_by_side[AI] / ".git").exists()

    def comparison(self) -> Comparison:
        """The two sides as the disk has them now, compared again only when a file changed."""
        private_folders = kb_module.excluded(self.kb)
        attachments = kb_module.attachment_folder(self.kb)
        mine, ai = (self.cache_by_side[side].version(self.root_by_side[side], private_folders, attachments)
                    if side == MINE or self.has_agent else None for side in SIDES)
        base_commit = self._base_commit() if ai else ""
        compared = (mine, ai, base_commit)
        if self._comparison is None or self._comparison[0] != compared:
            self._comparison = (compared, Comparison(mine, ai, self._base_version(base_commit, private_folders)))
        return self._comparison[1]

    def version(self, side: str) -> Version | None:
        """One side as the disk has it now; None for the agent's while it doesn't exist."""
        with self.lock:
            return self.comparison().version_by_side[side]

    def _base_commit(self) -> str:
        """The last commit of the user's notes the agent's branch holds."""
        snapshot = ai_copy.commit_id(self.kb, ai_copy.SNAPSHOT_REF)
        if snapshot and ai_copy.git(self.kb, "merge-base", "--is-ancestor", snapshot, ai_copy.AI_BRANCH,
                                    check=False) is not None:
            return snapshot
        return (ai_copy.git(self.kb, "merge-base", "HEAD", ai_copy.AI_BRANCH, check=False) or "").strip()

    def _base_version(self, commit: str, private_folders: list[str]) -> Version | None:
        source = (commit, tuple(private_folders))
        if self._base[0] != source:
            self._base = (source, ai_copy.committed_version(self.kb, commit) if commit else None)
        return self._base[1]

    def signature_by_left_key(self) -> dict[str, str]:
        """The differences the user chose to leave, each with the digest of its two versions at that moment."""
        try:
            return dict(json.loads((self.kb / LEFT).read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return {}

    def state(self) -> dict:
        """Every file with its places and differences, for the tree of the screen."""
        with self.lock:
            comparison = self.comparison()
            left = self.signature_by_left_key()
            undo, redo = (changes[-1].label if changes else "" for changes in (self.history.past, self.history.future))
            shown = (comparison, left, undo, redo, self.sync_error, self.has_agent, ai_copy.is_repository(self.kb))
            if self._state is None or self._state[0] != shown:
                self._state = (shown, self._new_state(comparison, left, undo, redo))
            return self._state[1]

    def _new_state(self, comparison: Comparison, signature_by_left_key: dict[str, str], undo: str, redo: str) -> dict:
        mine = comparison.version_by_side[MINE]
        entries = [self._entry(comparison, key, signature_by_left_key)
                   for key in (*comparison.pair_by_key, *comparison.move_by_key)]
        folders_by_side = {side: shown_folders(version) if (version := comparison.version_by_side[side]) else []
                           for side in SIDES}
        return {"version": uuid.uuid4().hex[:12], "name": self.kb.name, "path": str(self.kb), "entries": entries,
                "folders": folders_by_side, "private": list(mine.private_folders), "has_agent": self.has_agent,
                "is_repository": ai_copy.is_repository(self.kb), "has_ids": kb_ids.has_ids(mine),
                "n_of_notes": len(mine.notes), "attachments": mine.attachments, "sync_error": self.sync_error,
                "undo": undo, "redo": redo}

    def _entry(self, comparison: Comparison, key: str, signature_by_left_key: dict[str, str]) -> dict:
        kinds = comparison.kinds_by_key[key]
        entry: dict[str, object] = {"key": key}
        if key in comparison.move_by_key:
            move = comparison.move_by_key[key]
            entry.update(mine=move.mine, ai=move.ai, keys=[pair.key for pair in move.pairs])
        else:
            pair = comparison.pair_by_key[key]
            entry.update(mine=pair.mine, ai=pair.ai)
            if not comparison.version_by_side[MINE].is_open(pair.any_path):
                entry["private"] = True
        if kinds:
            entry["kinds"] = {kind: comparison.author(key, kind) for kind in kinds}
            if signature_by_left_key.get(key) == comparison.signature(key):
                entry["left"] = True
        return entry

    def note(self, key: str) -> dict:
        """One file as both sides have it, with the notes that link to the file."""
        with self.lock:
            comparison = self.comparison()
            pair = self._pair(comparison, key)
            return {"key": key, **{side: self._side_of_note(comparison, pair, side) for side in SIDES}}

    def _side_of_note(self, comparison: Comparison, pair: Pair, side: str) -> dict | None:
        path, version = pair.path(side), comparison.version_by_side[side]
        if path is None:
            return None
        is_text = path.casefold().endswith(kb_version.NOTE_SUFFIXES)
        # A private note opens for the user alone, straight from the disk.
        text = (version.text(path) if version.is_note(path) else text_of(self.root_by_side[side] / path) or "") \
            if is_text else ""
        parts = {part: note_text.part_of(path, text, part) for part in note_text.PARTS} if is_text else {}
        is_page = side == MINE and note_text.is_html(path) and pair.key in page_data.stored_json("kept-pages.json")
        linking_keys = [comparison.key_by_path_by_side[side][note] for note in comparison.linking_paths(side, path)]
        return {"path": path, **parts, "linking_keys": linking_keys, "is_page": is_page}

    @staticmethod
    def _pair(comparison: Comparison, key: str) -> Pair:
        pair = comparison.pair_by_key.get(key)
        if pair is None:
            raise kb_module.Changed("This note is no longer in either KB.")
        return pair

    def path_of_id(self, note_id: str) -> str | None:
        """The path in the user's KB of the note with this id."""
        with self.lock:
            pair = self.comparison().pair_by_key.get(note_id)
            return pair.mine if pair else None

    # ---- Changing them.
    def _draft(self, comparison: Comparison, side: str) -> Draft:
        version = comparison.version_by_side.get(side)
        if version is None:
            raise kb_module.Invalid("AI KB doesn't exist yet.")
        return Draft(self.root_by_side[side], version)

    def _run(self, change: Change) -> dict:
        """Run the change and commit the part on the agent's side. The answer names the correction the change makes, for
        the screen to ask the user the reason; "" when the change leaves the agent's text as it was."""
        correction_id = ""
        if change.steps:
            self.history.run(change)
            kb_comments.follow(self.kb, change.steps)
            correction_id = self._commit_agent_side(change)
        return {**self._answer(change), "correction": correction_id}

    @staticmethod
    def _answer(change: Change) -> dict:
        """The words that say what changed, and the note to show."""
        return {"label": change.label, "note": change.note}

    def undo(self) -> dict:
        with self.lock:
            shared_commit = self._base_commit() if self.has_agent else ""
            is_offered_again = self._offer_again(shared_commit)
            try:
                change = self.history.undo()
            except (kb_module.Invalid, OSError):
                if is_offered_again:
                    ai_copy.git(self.kb, "update-ref", ai_copy.SNAPSHOT_REF, shared_commit)
                raise
            kb_comments.follow(self.kb, [step.inverse() for step in reversed(change.steps)])
            self._commit_agent_side(change)
            return self._answer(change)

    def redo(self) -> dict:
        with self.lock:
            shared_commit = self._shared_commit(AI)
            change = self.history.redo()
            kb_comments.follow(self.kb, change.steps)
            change.shared_commit = change.shared_commit and shared_commit
            self._commit_agent_side(change)
            return self._answer(change)

    def _shared_commit(self, source: str) -> str:
        """The last version both sides shared, for a change the user takes from `source`; "" when that is their own side."""
        return self._base_commit() if source == AI and self.has_agent else ""

    def _offer_again(self, shared_commit: str) -> bool:
        """Keep on the agent's side the changes the user is about to give back, as differences: a sync since they took
        them made both sides equal, and `shared_commit` the last version they shared. Returns whether there was one."""
        change = self.history.past[-1] if self.history.past else None
        if change is None or change.shared_commit in ("", shared_commit):
            return False
        paths = sorted({file.relative_to(self.kb).as_posix() for file in change.files if file.is_relative_to(self.kb)})
        self._with_lock_retries(lambda: ai_copy.rewind_shared_version(
            self.kb, self.root_by_side[AI], shared_commit, change.shared_commit, paths))
        return True

    def _commit_agent_side(self, change: Change) -> str:
        """Commit the change's files on the agent's branch, those alone: the agent may have a piece of work open there.
        The edits of one note, one after the other, stay one commit until the user explains it or maintenance treats it.
        Returns the id of the correction the commit makes."""
        copy = self.root_by_side[AI]
        # The files on their way to another place wait in kulmine's own folder, which git has never seen.
        paths = sorted({str(file.relative_to(copy)) for file in change.files
                        if file.is_relative_to(copy) and not file.is_relative_to(copy / ai_copy.KULMINE_FOLDER)})
        if not paths:
            return ""
        trailer = kb_edits.EDIT_TRAILER + (change.note or paths[0])

        def is_edit_to_rewrite(commit: str) -> bool:
            """Whether the commit is the user's edit of the same note, still on this computer alone."""
            return ai_copy.git(copy, "log", "-1", "--format=%B", commit).strip().endswith(trailer) \
                and ai_copy.git(copy, "merge-base", "--is-ancestor", commit, ai_copy.REMOTE_AI, check=False) is None

        is_amended = is_edit_to_rewrite("HEAD") and not corrections.is_closed(self._last_correction_id())
        subject = ai_copy.git(copy, "log", "-1", "--format=%s").strip() if is_amended else change.label
        self._with_lock_retries(lambda: self._stage(copy, paths))
        with tempfile.TemporaryDirectory() as index_folder:
            # An index of the last commit and these files alone: the agent's own index may hold its open work.
            index = {"GIT_INDEX_FILE": str(Path(index_folder) / "index")}
            ai_copy.git(copy, "read-tree", "HEAD", env=index)
            self._stage(copy, paths, index)
            ai_copy.git(copy, "commit", "-q", "--allow-empty", *(["--amend"] if is_amended else []),
                        "-m", f"{subject}\n\n{trailer}", env=index)
        # A note back to its text before one of the user's last edits takes back that edit and the ones after it: an edit the
        # user explained is a commit of its own, and so is the change that undoes it.
        tree = ai_copy.git(copy, "rev-parse", "HEAD^{tree}")
        for n_of_edits in itertools.count(1):
            commit_before = f"HEAD~{n_of_edits}"
            if ai_copy.git(copy, "rev-parse", f"{commit_before}^{{tree}}") == tree:
                ai_copy.git(copy, "reset", "-q", "--soft", commit_before)
                return ""
            if not is_edit_to_rewrite(commit_before):
                return self._last_correction_id()

    @staticmethod
    def _stage(repository: Path, paths: list[str], index: dict[str, str] | None = None) -> None:
        """Stage the files and folders at `paths` as they are on the disk. The Mac's disk finds `tools.md` under `Tools.md`
        too, so git alone would keep the old name after a rename that changes only the case."""
        old_paths = [path for path in paths if kb_module.is_other_case_on_disk(repository, path)]
        current_paths = [path for path in paths if path not in old_paths]
        for listed_paths, command in ((old_paths, ["rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch"]),
                                      (current_paths, ["add", "-A"])):
            if listed_paths:
                ai_copy.git(repository, *command, "--pathspec-from-file=-", "--pathspec-file-nul", stdin="\0".join(listed_paths),
                            env={"GIT_LITERAL_PATHSPECS": "1", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.ignorecase",
                                 "GIT_CONFIG_VALUE_0": "false", **(index or {})})

    def _last_correction_id(self) -> str:
        """The correction the last commit of the agent's branch makes; "" when it makes none."""
        edit_id = kb_edits.last_edit_id(self.kb)
        return corrections.full_id("kb", edit_id) if edit_id else ""

    @staticmethod
    def _with_lock_retries(run_git: Callable[[], object]) -> None:
        """Run a git command again while another one, of the agent's or of a sync, holds the index for a moment."""
        for is_last_try in [False] * (LOCK_TRIES - 1) + [True]:
            try:
                run_git()
                return
            except ai_copy.Invalid as error:
                if is_last_try or "index.lock" not in str(error):
                    raise
                time.sleep(0.2)

    # ---- One note.
    def edit(self, key: str, side: str, part: str, typed: object, base: object) -> dict:
        """Save one part of a note as the user types. `base` is the text the typing started from: when the note changed
        meanwhile, the two texts merge and the user's words win."""
        for _ in range(N_OF_SAVES_BEFORE_REFUSAL - 1):
            try:
                return self._save_typed(key, side, part, typed, base)
            except kb_module.Changed:
                # Another program wrote the file between its reading and its writing here: the new reading has its text.
                continue
        return self._save_typed(key, side, part, typed, base)

    def _save_typed(self, key: str, side: str, part: str, typed: object, base: object) -> dict:
        with self.lock:
            comparison = self.comparison()
            path = self._pair(comparison, key).path(side)
            if path is None or part not in note_text.PARTS:
                raise kb_module.Changed("This note no longer exists.")
            draft = self._draft(comparison, side)
            text = draft.text(path)
            current = note_text.part_of(path, text, part)
            if part == "body" and current != base:
                typed = kb_merge.merged_typing(str(base), str(typed), str(current))
            draft.write(path, note_text.with_part(path, text, part, typed))
            answer = self._run(Change(f"Edited {stem_of(path)}", draft.steps, key, f"{side}:{key}:{part}"))
            return {**answer, "saved": typed}

    def create(self, side: str, folder: str, name: str = "Untitled", body: str = "") -> dict:
        with self.lock:
            comparison = self.comparison()
            draft = self._draft(comparison, side)
            path = draft.free_path(note_path_on(draft.version, joined(self._checked_folder(folder), checked_name(name) + ".md")))
            note_id = note_text.new_id()
            draft.write(path, note_text.with_id(path, note_text.fitted(path, body), note_id))
            return self._run(Change(f"Created {stem_of(path)} in {place_name(folder)}", draft.steps, note_id))

    @staticmethod
    def _checked_folder(folder: str) -> str:
        names = [name for name in folder.split("/") if name]
        if any(checked_name(name) != name for name in names):
            raise kb_module.Invalid(f"{folder} is not a folder of the KB.")
        return "/".join(names)

    def create_folder(self, side: str, folder: str) -> dict:
        with self.lock:
            folder = self._checked_folder(folder)
            self._draft(self.comparison(), side)
            return self._run(Change(f"Created the folder {name_of(folder)}", [MakeFolder(self.root_by_side[side] / folder)]))

    def place(self, key: str, side: str, folder: str | None = None, name: str | None = None) -> dict:
        """Move a note or a folder into another folder, or give it another name; the links follow it."""
        with self.lock:
            comparison = self.comparison()
            draft = self._draft(comparison, side)
            is_folder = key.startswith(FOLDER_PREFIX)
            path = key.removeprefix(FOLDER_PREFIX) if is_folder else self._pair(comparison, key).path(side)
            if not path:
                raise kb_module.Changed("This note no longer exists.")
            skill_path = f"{path}/{kb_module.SKILL_FILE}" if is_folder else path
            if kb_module.is_skill_file(skill_path) and skill_path in draft.version.files:
                return self._place_skill(draft, skill_path, side, folder, name, "" if is_folder else key)
            if path == kb_module.SKILLS and holds_skills(draft.version):
                raise kb_module.Invalid(kb_module.SKILL_STAYS.format(name="this folder"))
            suffix = "" if is_folder else suffix_of(path)
            new_name = name_of(path) if name is None else checked_name(name) + (
                "" if is_folder or name.casefold().endswith(suffix.casefold()) and suffix not in kb_version.NOTE_SUFFIXES
                else suffix)
            new_path = joined(folder_of(path) if folder is None else self._checked_folder(folder), new_name)
            if not is_folder and folder is not None:
                new_path = note_path_on(draft.version, new_path)
            if new_path == path:
                return self._answer(Change("", [], "" if is_folder else key))
            if is_folder and is_under(new_path, path):
                raise kb_module.Invalid("A folder can't move into itself.")
            n_of_relinked_notes = self._move_folders(draft, {path: new_path}) if is_folder \
                else self._move_file(draft, path, new_path)
            steps = [*draft.steps, *(self._settings_steps({path: new_path}) if side == MINE else [])]
            label = f"Made {stem_of(path)} the KB skill {stem_of(new_path)}" if kb_module.is_skill_file(new_path) \
                else place_label(path, new_path, is_folder)
            label += relinking_label(n_of_relinked_notes)
            return self._run(Change(label, steps, "" if is_folder else key))

    def _place_skill(self, draft: Draft, path: str, side: str, folder: str | None, name: str | None, key: str) -> dict:
        """Give a skill another name: the one of its folder, and of the `name` in its text. The skill stays among the
        others."""
        if folder is not None and self._checked_folder(folder) != kb_module.SKILLS:
            raise kb_module.Invalid(kb_module.SKILL_STAYS.format(name=stem_of(path)))
        new_path = path if name is None else stored_path(joined(kb_module.SKILLS, checked_name(name) + ".md"))
        if not kb_module.is_skill_file(new_path):
            raise kb_module.Invalid("Type a name with letters or numbers.")
        if new_path == path:
            return self._answer(Change("", [], key))
        if n_of_files_under(draft.version, folder_of(new_path)):
            raise kb_module.Invalid(f"{stem_of(new_path)} already exists in {kb_module.SKILLS}.")
        new_folder_by_folder = {folder_of(path): folder_of(new_path)}
        n_of_relinked_notes = self._move_folders(draft, new_folder_by_folder)
        steps = [*draft.steps, *(self._settings_steps(new_folder_by_folder) if side == MINE else [])]
        return self._run(Change(place_label(path, new_path, False) + relinking_label(n_of_relinked_notes), steps, key))

    @staticmethod
    def _move_file(draft: Draft, path: str, new_path: str) -> int:
        """Returns the number of notes with a rewritten link."""
        if (namesake := draft.version.path_like(new_path)) and namesake != path:
            raise kb_module.Invalid(f"{stem_of(new_path)} already exists in {place_name(folder_of(new_path))}.")
        return draft.move({path: new_path})

    @staticmethod
    def _move_folders(draft: Draft, new_folder_by_folder: dict[str, str], kept_paths: Collection[str] = ()) -> int:
        """Move folders at once, since one may take the place of another. The files at `kept_paths` stay in the old folder.
        Returns the number of notes with a rewritten link."""
        def is_in_moved_folder(path: str) -> bool:
            return any(is_under(path, folder) for folder in new_folder_by_folder)

        new_path_by_path = {path: kb_version.place(path, new_folder_by_folder) for path in draft.version.files
                            if is_in_moved_folder(path) and path not in kept_paths}
        moved_folders = {kb_module.comparable(folder) for folder in (*new_folder_by_folder, *draft.left_folders)}
        if any(is_in_moved_folder(path) for path in kept_paths) \
                or any((draft.root / new_folder).exists() and kb_module.comparable(new_folder) not in moved_folders
                       for new_folder in new_folder_by_folder.values()):
            # Two folders join, or some files stay: each file goes by itself.
            for new_path in new_path_by_path.values():
                if (namesake := draft.version.path_like(new_path)) and namesake not in new_path_by_path:
                    raise kb_module.Invalid(f"{stem_of(new_path)} already exists in {place_name(folder_of(new_path))}.")
            return draft.move(new_path_by_path)
        return draft.move(new_path_by_path, new_folder_by_folder)

    def _settings_steps(self, new_path_by_path: dict[str, str]) -> list[Step]:
        """The settings that name a folder follow its move: a private folder stays private under its new name, and
        Obsidian keeps putting the attachments in the folder they are in."""
        steps: list[Step] = []
        for listing in (kb_module.EXCLUDED, kb_module.LINT_SKIPPED):
            folders = kb_module.excluded(self.kb, listing)
            moved_folders = sorted(kb_version.place(folder, new_path_by_path) for folder in folders)
            if moved_folders != folders:
                content = json.dumps({"folders": moved_folders}, indent=2, ensure_ascii=False) + "\n"
                steps.append(Write(self.kb / listing, text_of(self.kb / listing), content))
        attachments = kb_module.attachment_folder(self.kb)
        moved_attachments = kb_version.place(attachments, new_path_by_path)
        if moved_attachments != attachments:
            settings = {**kb_module.obsidian_settings(self.kb), "attachmentFolderPath": moved_attachments}
            file = self.kb / kb_module.OBSIDIAN_SETTINGS
            steps.append(Write(file, text_of(file), json.dumps(settings, indent=2, ensure_ascii=False)))
        return steps

    def delete(self, key: str, side: str) -> dict:
        with self.lock:
            comparison = self.comparison()
            draft = self._draft(comparison, side)
            path = key.removeprefix(FOLDER_PREFIX) if key.startswith(FOLDER_PREFIX) \
                else self._pair(comparison, key).path(side)
            if not path:
                raise kb_module.Changed("This note no longer exists.")
            label = f"Deleted {stem_of(path)} from {NAME_OF_SIDE[side]}"
            if kb_module.is_skill_file(path):
                path = folder_of(path)
                label += skill_files_label(n_of_files_under(draft.version, path) - 1)
            draft.delete(path)
            return self._run(Change(label, draft.steps, key))

    def paste(self, side: str, content_type: str, encoded_content: str, name: str = "") -> dict:
        """Save a file pasted or dropped in a note into the KB's attachment folder, and answer with the name to embed: its
        own, or one with the time for a screenshot, which every browser calls `image.png`."""
        suffix = SUFFIX_BY_PASTED_TYPE.get(content_type)
        if suffix is None:
            raise kb_module.Invalid("A note accepts images, PDF files and HTML pages.")
        try:
            content = base64.b64decode(encoded_content, validate=True)
        except binascii.Error as error:
            raise kb_module.Invalid("The file arrived damaged. Add it again.") from error
        own_name = kb_module.safe_name(Path(name).stem)
        if own_name in ("", "image"):
            own_name = f"Pasted image {datetime.datetime.now():%Y%m%d%H%M%S}"
        with self.lock:
            draft = self._draft(self.comparison(), side)
            path = draft.free_path(joined(draft.version.attachments, own_name + suffix))
            draft.write(path, content.decode("utf-8", errors="surrogateescape"))
            answer = self._run(Change(f"Added {name_of(path)}", draft.steps))
            return {**answer, "name": name_of(path)}

    # ---- Copying between the two sides.
    def copy(self, keys: Iterable[str], source: str, parts: Iterable[str] = (), label: str = "") -> dict:
        """Make the other side match `source` on each difference: on the given parts of a note alone, its `name` and its
        `folder` among them, or on everything that differs. A file the source lacks leaves the other side."""
        with self.lock:
            if source == AI and self.has_agent:
                self._repair_agent_links()
            comparison, target = self.comparison(), other(source)
            draft = self._draft(comparison, target)
            keys, parts = list(keys), list(parts)
            new_folder_by_folder: dict[str, str] = {}
            n_of_relinked_notes = 0
            # The other files of a skill come or go with it.
            keys_of_skill_files = {pair.key for key in keys if (skill := comparison.pair_by_key.get(key))
                                   for pair in pairs_of_skill_files(comparison, skill)}
            for key in keys:
                if key in keys_of_skill_files:
                    continue
                if move := comparison.move_by_key.get(key):
                    if move.path(target) in new_folder_by_folder:
                        continue
                    moves_to_take = folders_to_take(comparison, move, source, parts, new_folder_by_folder)
                    kept_paths = {pair.path(target) for pair in comparison.pair_by_key.values() if pair.is_in_one_folder}
                    n_of_relinked_notes += self._move_folders(draft, moves_to_take, kept_paths)
                    new_folder_by_folder.update(moves_to_take)
                else:
                    n_of_relinked_notes += self._copy_pair(comparison, draft, self._pair(comparison, key), source, parts)
            note = keys[0] if len(keys) == 1 else ""
            steps = [*draft.steps, *(self._settings_steps(new_folder_by_folder) if source == AI else [])]
            label = label or copy_label(comparison, keys[0], source, parts, n_of_relinked_notes)
            return self._run(Change(label, steps, note, shared_commit=self._shared_commit(source)))

    def _copy_pair(self, comparison: Comparison, draft: Draft, pair: Pair, source: str, parts: list[str]) -> int:
        """Copy one file or the given parts of it. Returns the number of notes whose links follow its new place."""
        source_path, target_path = pair.path(source), pair.path(other(source))
        skill_files = pairs_of_skill_files(comparison, pair)
        if source_path is None:
            is_whole_folder = len(skill_files) + 1 == n_of_files_under(draft.version, folder_of(target_path))
            deleted_paths = [folder_of(target_path)] if skill_files and is_whole_folder \
                else [*(skill_file.path(other(source)) for skill_file in skill_files), target_path]
            for path in deleted_paths:
                draft.delete(path)
            return 0
        if target_path is None:
            folder = folder_of(self._add(comparison, draft, source_path, source))
            for path in (skill_file.path(source) for skill_file in skill_files):
                self._add(comparison, draft, path, source, joined(folder, path[len(folder_of(source_path)) + 1:]))
            return 0
        kinds = comparison.kinds_by_key[pair.key]
        new_path = path_to_take(comparison, pair, source, parts)
        is_note = comparison.version_by_side[source].is_note(source_path)
        if is_note:
            copied_parts = parts or [part for kind in kinds for part in PARTS_BY_KIND.get(kind, ())]
            source_text = self._translated(comparison, source, source_path, target_path)
            # The parts go into the form of the note's new place, a skill's or any other note's.
            target_text = note_text.fitted(new_path, draft.text(target_path), target_path)
            for part in copied_parts:
                if part not in PLACE_KINDS:
                    target_text = note_text.with_part(new_path, target_text, part,
                                                      note_text.part_of(source_path, source_text, part))
            draft.write(target_path, target_text)
        elif "text" in kinds and (not parts or "body" in parts):
            draft.write(target_path, text_of(self.root_by_side[source] / source_path) or "")
        if new_path == target_path:
            return 0
        if kb_module.is_skill_file(target_path) and kb_module.is_skill_file(new_path) \
                and not n_of_files_under(draft.version, folder_of(new_path)):
            return self._move_folders(draft, {folder_of(target_path): folder_of(new_path)})
        return self._move_file(draft, target_path, new_path)

    def _add(self, comparison: Comparison, draft: Draft, source_path: str, source: str, skill_file_path: str = "") -> str:
        """Add a file the other side lacks, with the images and documents its note embeds that are missing there too. A file of
        a skill goes to `skill_file_path`, in the skill's folder. Returns the path of the new file."""
        version = comparison.version_by_side[source]
        folder = comparison.folder_on(other(source), folder_of(source_path))
        if skill_file_path and draft.version.path_like(skill_file_path):
            # The skill's note embeds the file, and brought it along.
            return skill_file_path
        path = skill_file_path or draft.free_path(joined(folder, name_of(source_path)))
        if not version.is_note(source_path):
            draft.write(path, text_of(self.root_by_side[source] / source_path) or "")
            return path
        text = note_text.fitted(path, self._translated(comparison, source, source_path, path), source_path)
        # An id given after the copy would count as an edit, and stop the undo.
        if not version.ids.get(source_path) and kb_ids.has_ids(comparison.version_by_side[MINE]):
            text = note_text.with_id(path, text, note_text.new_id())
        draft.write(path, text)
        for target in note_text.link_targets(version.text(source_path)):
            attachment = version.reached(target, source_path)
            if attachment and not version.is_note(attachment) and version.is_open(attachment) \
                    and not self.pair_at(comparison, source, attachment).path(other(source)) \
                    and not draft.version.path_like(attachment):
                draft.write(attachment, text_of(self.root_by_side[source] / attachment) or "")
        return path

    @staticmethod
    def pair_at(comparison: Comparison, side: str, path: str) -> Pair:
        return comparison.pair_by_key[comparison.key_by_path_by_side[side][path]]

    @staticmethod
    def _translated(comparison: Comparison, source: str, source_path: str, target_path: str) -> str:
        """The source's note, with its links written with the names of the other side."""
        target_path_by_path = {pair.path(source): pair.path(other(source)) for pair in comparison.pair_by_key.values()
                               if pair.mine and pair.ai}
        translation = Translation(comparison.version_by_side[source], comparison.version_by_side[other(source)],
                                  target_path_by_path)
        return translation.of(comparison.version_by_side[source].text(source_path), source_path, target_path)

    def copy_passage(self, key: str, source: str, before: str, passage: str, after: str, base: str) -> dict:
        """Put a passage of the source's note between `before` and `after` in the other side's, whose text was `base`."""
        with self.lock:
            comparison = self.comparison()
            pair = self._pair(comparison, key)
            source_path, target_path = pair.path(source), pair.path(other(source))
            if source_path is None or target_path is None:
                raise kb_module.Changed("This note is no longer in both KBs.")
            draft = self._draft(comparison, other(source))
            text = draft.text(target_path)
            if note_text.part_of(target_path, text, "body") != base:
                raise kb_module.Changed("The note changed meanwhile. Compare the passage again.")
            target_path_by_path = {shared.path(source): shared.path(other(source))
                                   for shared in comparison.pair_by_key.values() if shared.mine and shared.ai}
            passage = Translation(comparison.version_by_side[source], draft.version, target_path_by_path).of(
                passage, source_path, target_path)
            draft.write(target_path, note_text.with_part(target_path, text, "body", before + passage + after))
            target_name = NAME_OF_SIDE[other(source)]
            label = f"Copied the passage to {target_name}" if passage.strip() else f"Deleted the passage from {target_name}"
            return self._run(Change(label, draft.steps, key, shared_commit=self._shared_commit(source)))

    def copy_kind(self, kind: str, source: str) -> dict:
        """Copy one kind of difference on every note that has it and that the user did not leave different."""
        with self.lock:
            comparison = self.comparison()
            signature_by_left_key = self.signature_by_left_key()
            keys = [key for key, kinds in comparison.kinds_by_key.items() if kind in kinds
                    and signature_by_left_key.get(key) != comparison.signature(key)]
            if kind not in PARTS_BY_KIND or not keys:
                raise kb_module.Invalid("Nothing to copy.")
            label = f"Copied the {NAME_BY_KIND[kind]} of {len(keys)} note{'s' * (len(keys) != 1)} to " \
                    f"{NAME_OF_SIDE[other(source)]}"
            return self.copy(keys, source, PARTS_BY_KIND[kind], label)

    def copy_all(self) -> dict:
        """Bring every change of the agent into the user's KB, except the differences they left, after the agent's side
        has taken in the user's latest edits."""
        with self.lock:
            if not self.has_agent:
                raise kb_module.Invalid("AI KB doesn't exist yet.")
            offered_keys = self._keys_of_agent(self.comparison())
            if not self.sync():
                raise kb_module.Changed(f"The agent is writing in {NAME_OF_SIDE[AI]}. Copy its changes when it finishes.")
            if self.sync_error:
                raise kb_module.Invalid(self.sync_error)
            comparison = self.comparison()
            left_keys = self._left_keys(comparison)
            keys = self._keys_of_agent(comparison)
            copying = CopyAll(self.root_by_side, comparison, left_keys, self._agent_paths())
            steps = [*copying.steps(), *self._settings_steps(copying.new_folder_by_folder)]
            if not steps:
                raise kb_module.Invalid("Nothing to copy. You and the agent changed the same notes, and your version stays."
                                        if offered_keys else "Nothing to copy.")
            n_of_changes = max(len(keys), 1)
            label = f"Copied {n_of_changes} change{'s' * (n_of_changes != 1)} to {NAME_OF_SIDE[MINE]}"
            # The two sides changed the same lines: the user's version won when the agent's side took in their edits.
            if n_of_kept := sum(not comparison.kinds_by_key.get(key) for key in offered_keys):
                label += f", kept your version of {n_of_kept} note{'s' * (n_of_kept != 1)} you both changed"
            return self._run(Change(label, steps, shared_commit=self._shared_commit(AI)))

    def _left_keys(self, comparison: Comparison) -> set[str]:
        """The differences the user chose to leave, as long as neither side has changed them since."""
        return {key for key, signature in self.signature_by_left_key().items()
                if comparison.kinds_by_key.get(key) and signature == comparison.signature(key)}

    def _keys_of_agent(self, comparison: Comparison) -> set[str]:
        """The differences the agent made, alone or with the user, without the ones the user chose to leave."""
        left_keys = self._left_keys(comparison)
        return {key for key, kinds in comparison.kinds_by_key.items() if key not in left_keys
                and any(comparison.author(key, kind) != MINE for kind in kinds)}

    def _agent_paths(self) -> set[str]:
        """The files the agent wrote, moved or deleted since the last version both sides shared."""
        listing = ai_copy.git(self.kb, "diff", "--name-only", "-z", "--no-renames", self._base_commit(), ai_copy.AI_BRANCH)
        return set(filter(None, listing.split("\0")))

    def leave(self, keys: Iterable[str]) -> dict:
        """Stop showing these differences until one of the two sides changes again."""
        with self.lock:
            comparison, keys = self.comparison(), list(keys)
            signature_by_key = {key: comparison.signature(key) for key in keys if comparison.kinds_by_key.get(key)}
            return self._write_left(comparison, keys, self.signature_by_left_key() | signature_by_key, "Ignored")

    def stop_leaving(self, keys: Iterable[str]) -> dict:
        """Show these differences again."""
        with self.lock:
            comparison, keys = self.comparison(), list(keys)
            signature_by_key = {key: signature for key, signature in self.signature_by_left_key().items() if key not in keys}
            return self._write_left(comparison, keys, signature_by_key, "Stopped ignoring")

    def _write_left(self, comparison: Comparison, changed_keys: list[str], signature_by_left_key: dict[str, str],
                    verb: str) -> dict:
        """Save the differences the user leaves, without stale differences. `verb` opens the label of the change."""
        kept_signature_by_key = {key: signature for key, signature in signature_by_left_key.items()
                                 if comparison.kinds_by_key.get(key)}
        content = json.dumps(kept_signature_by_key, indent=2, ensure_ascii=False) + "\n"
        step = Write(self.kb / LEFT, text_of(self.kb / LEFT), content)
        subject = shown_title(comparison, changed_keys[0]) if len(changed_keys) == 1 else f"{len(changed_keys)} differences"
        return self._run(Change(f"{verb} {subject}", [step] if step.before != step.after else [], next(iter(changed_keys), "")))

    # ---- A page of a project that becomes a note.
    def keep_page(self, root: Path, relative: str, folder: str) -> dict:
        """Move a page of the project at `root` into the user's KB, where its id carries its comments and replies
        along."""
        page = page_data.page_file(root, relative)
        if page is None:
            raise kb_module.Changed("This page is no longer in its project.")
        with self.lock:
            draft = self._draft(self.comparison(), MINE)
            path = draft.free_path(joined(self._checked_folder(folder), checked_name(page_data.title_of(page)) + ".html"))
            page_text = text_of(page) or ""
            note_id = note_text.id_of(path, page_text) or note_text.new_id()
            steps: list[Step] = [Write(self.kb / path, None, note_text.with_id(path, page_text, note_id)),
                                 Write(page, page_text, None)]
            store, store_of_note = (page_data.file_of(place) for place in (page_data.place_of_store(page), page_data.place_of_note_store(note_id)))
            if store.is_file():
                steps.append(Move(store, store_of_note))
            page_data.keep(root, relative, note_id)
            return self._run(Change(f"Moved {stem_of(path)} to {place_name(folder)} in {NAME_OF_SIDE[MINE]}", steps, note_id))

    # ---- The user's latest notes on the agent's side.
    def sync(self) -> bool:
        """Bring the user's latest notes to the agent's side, unless the agent has a piece of work open there. Returns
        whether it ran."""
        if not self.has_agent or ai_copy.is_notes_only(self.kb):
            return False
        with self.lock:
            copy = self.root_by_side[AI]
            if ai_copy.git(copy, "status", "--porcelain").strip():
                return False
            try:
                ai_copy.bring_in(self.kb, copy, ai_copy.user_snapshot(self.kb))
                self._repair_agent_links()
                self.sync_error = ""
            except ai_copy.Invalid as error:
                self.sync_error = str(error)
            return True

    def _repair_agent_links(self) -> None:
        """Repair the links the agent broke with a rename of its own, while the user's KB still has the old names to tell
        their notes."""
        copy = self.root_by_side[AI]
        if ai_copy.is_notes_only(self.kb) or ai_copy.git(copy, "status", "--porcelain").strip():
            return
        comparison = self.comparison()
        ai_copy.repair_links(self.kb, copy, comparison.version_by_side[MINE], comparison.ai_path_by_mine)

    # ---- Search.
    def search(self, query: str) -> list[dict]:
        """The files that match the query: by name, by their words, then by meaning, each with the passage that matches.
        The agent's side adds the files the user's lacks."""
        with self.lock:
            comparison = self.comparison()
        words = kb_module.comparable(query).split()
        if not words:
            return []
        matches: dict[str, dict] = {}

        def add(side: str, path: str, by: str, snippet: str = "") -> None:
            key = comparison.key_by_path_by_side[side].get(path)
            if key and key not in matches and len(matches) < MAX_MATCHES:
                matches[key] = {"key": key, "side": side, "path": path, "by": by, "snippet": snippet}

        only_agents = [pair.ai for pair in comparison.pair_by_key.values() if not pair.mine]
        sources = [(MINE, sorted(comparison.version_by_side[MINE].files)), (AI, sorted(only_agents))]
        for side, paths in sources:
            name_by_path = {path: name_of(kb_module.shown_path(path)) for path in paths}
            for path in sorted(paths, key=lambda path: (len(name_by_path[path]), path)):
                if all(word in kb_module.comparable(name_by_path[path]) for word in words):
                    add(side, path, "name")
        for side, paths in sources:
            version = comparison.version_by_side[side]
            for path in paths:
                if version.is_note(path) and (snippet := matching_snippet(readable_text(version, path), words)):
                    add(side, path, "words", snippet)
        for side, is_agent in ((MINE, False), (AI, True)):
            if comparison.version_by_side[side]:
                for match in kb_module.search(self.kb, query, 8, agents=is_agent):
                    add(side, match["path"], "meaning", str(match.get("summary") or ""))
        return list(matches.values())

    def search_text(self, query: str) -> dict:
        """Every passage of the notes with the words of the query (`kb_text_search`)."""
        with self.lock:
            comparison = self.comparison()
        return kb_text_search.search_text(comparison, query)


def readable_text(version: Version, path: str) -> str:
    """The words of a file a search reads: a page's, or a note's summary, aliases and body."""
    text = version.text(path)
    if note_text.is_html(path):
        return note_text.words_of_html(text)
    summary, aliases, body = (note_text.part_of(path, text, part) for part in ("summary", "aliases", "body"))
    return "\n".join([str(summary), *aliases, note_text.words_of_markdown(str(body))]).strip()


def matching_snippet(text: str, words: list[str]) -> str:
    """The part of the text around the first of the words, or "" when one is missing."""
    comparable_text = kb_module.comparable(text)
    positions = [comparable_text.find(word) for word in words]
    if -1 in positions:
        return ""
    start = text.rfind(" ", 0, max(0, min(positions) - SNIPPET_CHARS // 4)) + 1
    return " ".join(text[start:start + SNIPPET_CHARS].split())


def checked_name(name: str) -> str:
    safe_name = kb_module.safe_name(name)
    if not safe_name:
        raise kb_module.Invalid("Type a name.")
    return safe_name


def place_name(folder: str) -> str:
    return folder or "the root folder"


def shown_title(comparison: Comparison, key: str) -> str:
    """The name of the note, or of the moved folder, with this key."""
    if key in comparison.move_by_key:
        return name_of(comparison.move_by_key[key].mine)
    pair = comparison.pair_by_key.get(key)
    return stem_of(pair.any_path) if pair else "the note"


def path_to_take(comparison: Comparison, versions: Pair | FolderMove, source: str, parts: list[str]) -> str:
    """The path of a file or a folder on the other side once it takes the name, the folder or both from `source`. A new
    folder the other side has under another name keeps that name."""
    paths = versions.path(source), versions.path(other(source))
    source_path, target_path = map(kb_module.shown_path, paths)
    copied_kinds = [kind for kind in comparison.kinds_by_key[versions.key] if not parts or kind in parts]
    folder = comparison.folder_on(other(source), folder_of(source_path)) if "folder" in copied_kinds else folder_of(target_path)
    new_shown_path = joined(folder, name_of(source_path if "name" in copied_kinds else target_path))
    return stored_path(new_shown_path) if any(map(kb_module.is_skill_file, paths)) else new_shown_path


def folders_to_take(comparison: Comparison, move: FolderMove, source: str, parts: list[str],
                    moved_folders: Collection[str] = ()) -> dict[str, str]:
    """The new path of a folder on the other side, and of the folders in its way: one that takes the name of a renamed
    folder needs that one renamed too. `moved_folders` are already out of the way."""
    target = other(source)
    move_by_folder = {candidate.path(target): candidate for candidate in comparison.move_by_key.values()}
    new_folder_by_folder: dict[str, str] = {}
    next_move: FolderMove | None = move
    while next_move and next_move.path(target) not in {*new_folder_by_folder, *moved_folders}:
        new_folder = path_to_take(comparison, next_move, source, parts if next_move is move else [])
        new_folder_by_folder[next_move.path(target)] = new_folder
        next_move = move_by_folder.get(new_folder)
    return new_folder_by_folder


def place_label(path: str, new_path: str, is_folder: bool) -> str:
    """The words for a rename, a move or both."""
    path, new_path = kb_module.shown_path(path), kb_module.shown_path(new_path)
    # Between two files with one title only the suffix differs.
    shown_name = name_of if is_folder or stem_of(path) == stem_of(new_path) and name_of(path) != name_of(new_path) else stem_of
    new_folder = place_name(folder_of(new_path))
    if name_of(path) == name_of(new_path):
        return f"Moved {shown_name(path)} to {new_folder}"
    renaming = f"Renamed {shown_name(path)} to {shown_name(new_path)}"
    return renaming if folder_of(path) == folder_of(new_path) else f"{renaming} and moved it to {new_folder}"


def pairs_of_skill_files(comparison: Comparison, skill: Pair) -> list[Pair]:
    """The other files in the folder of a skill that one side alone has, when that side alone has them too."""
    sides = [side for side in SIDES if skill.path(side)]
    if len(sides) != 1 or not kb_module.is_skill_file(skill.path(sides[0])):
        return []
    [side] = sides
    skill_folder = folder_of(skill.path(side))
    return [pair for pair in comparison.pair_by_key.values() if pair != skill and pair.path(other(side)) is None
            and is_under(pair.path(side), skill_folder) and comparison.version_by_side[side].is_open(pair.path(side))]


def skill_files_label(n_of_other_files: int) -> str:
    return f" with the {n_of_other_files} other file{'s' * (n_of_other_files != 1)} of its folder" if n_of_other_files else ""


def relinking_label(n_of_relinked_notes: int) -> str:
    return f", updated the links in {n_of_relinked_notes} note{'s' * (n_of_relinked_notes != 1)}" if n_of_relinked_notes else ""


def copy_label(comparison: Comparison, key: str, source: str, parts: list[str], n_of_relinked_notes: int) -> str:
    target_name, title = NAME_OF_SIDE[other(source)], shown_title(comparison, key)
    pair = comparison.pair_by_key.get(key)
    if pair and None in (pair.mine, pair.ai):
        action_phrase = f"Deleted {title} from" if pair.path(source) is None else f"Added {title} to"
        return f"{action_phrase} {target_name}{skill_files_label(len(pairs_of_skill_files(comparison, pair)))}"
    if set(parts or comparison.kinds_by_key.get(key, ())) <= set(PLACE_KINDS):
        new_path_by_path = {pair.path(other(source)): path_to_take(comparison, pair, source, parts)} if pair \
            else folders_to_take(comparison, comparison.move_by_key[key], source, parts)
        first_label, *other_labels = (place_label(path, new_path, pair is None) for path, new_path in new_path_by_path.items())
        labels = [first_label, *(label[0].lower() + label[1:] for label in other_labels)]
        return f"{', '.join(labels)} in {target_name}" + relinking_label(n_of_relinked_notes)
    if parts and pair:
        copied_names = " and ".join(NAME_BY_PART.get(part, part) for part in parts)
        source_path = pair.path(source)
        source_text = comparison.version_by_side[source].text(source_path)
        if not any(part in PLACE_KINDS or note_text.part_of(source_path, source_text, part) for part in parts):
            return f"Deleted the {copied_names} of {title} from {target_name}"
        return f"Copied the {copied_names} of {title} to {target_name}"
    return f"Copied {title} to {target_name}"

