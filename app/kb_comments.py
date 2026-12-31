"""The user's comments on the notes of their knowledge base (KB), in My KB and in AI KB, and the agent's answers.

They are in `notes/comments.json`, among the user's records (`records.py`) in that KB, and without git there in
`kb-comments.json`, in the app's own folder (`$KULMINE_APP_HOME`), by the path of the KB. Each KB has the two collections of a page's store (`page_data.py`),
`comments` and `replies`. A comment on a note holds, beside its `text` and its time `at`:

- `side`: `mine` for My KB, `ai` for AI KB;
- `path`: the note's path on that side, kept up to date when the note is renamed or moved;
- `note`: the note's id, "" for a note without one, whose comments follow only the renames and the moves made in the app;
- `quote` and `nth`: the passage as the markdown writes it, and how many times the note holds it before.

The agent gets no comment on a private note, and none on a deleted one unless it has already answered in its thread.
`corrections.py` lists the others. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Optional

import ai_copy
import corrections
import kb as kb_module
import kb_version
import note_text
import page_data
import records
from kb_compare import AI, MINE, SIDES
from kb_history import Move, Step

STORE = "kb-comments.json"
COLLECTIONS = ("comments", "replies")
# The parts of a comment on the disk. The screen sends back the ones `read` adds too, such as `is_gone`.
STORED_PARTS = ("kind", "quote", "nth", "text", "at", "side", "path", "note")


class Notes:
    """The notes of both sides of a KB on the disk. `version_of(side)` gives a reading of a side the caller already has."""

    def __init__(self, kb: Path, version_of: Optional[Callable[[str], Optional[kb_version.Version]]] = None) -> None:
        self.folder_by_side = {MINE: kb, AI: ai_copy.copy_path(kb)}
        self.private_folders = kb_module.excluded(kb)
        self.version_of = version_of or self._read_version
        self._version_by_side: dict[str, kb_version.Version] = {}

    def _read_version(self, side: str) -> kb_version.Version:
        if side not in self._version_by_side:
            self._version_by_side[side] = kb_version.DiskCache().version(self.folder_by_side[side], self.private_folders)
        return self._version_by_side[side]

    def is_private(self, path: str) -> bool:
        return any(kb_version.is_under(path, folder) for folder in self.private_folders)

    def id_at(self, side: str, path: str) -> str | None:
        """The id of the note at `path`, "" for a note without one; None when the file is missing."""
        try:
            text = (self.folder_by_side[side] / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        return note_text.id_of(path, text)

    def path_of(self, comment: dict) -> str | None:
        """The present path of the commented note; None when its side no longer has the note."""
        side, path, note_id = comment["side"], comment["path"], comment.get("note") or ""
        id_there = self.id_at(side, path)
        if id_there is not None and id_there == note_id or not note_id:
            return path if id_there is not None else None
        # Only a deleted note, or one renamed or moved outside the app, needs a reading of the whole side.
        version = self.version_of(side)
        if version and (paths := version.paths_by_id().get(note_id)):
            return min(paths)
        # The user may have removed the id.
        return path if id_there == "" else None


def with_every_collection(collections: dict) -> dict[str, dict]:
    return {collection: dict(collections.get(collection) or {}) for collection in COLLECTIONS}


def record_file(kb: Path) -> Path | None:
    """The file with the comments in the KB's records, with the ones the app's own folder had; None without git there."""
    folder = records.folder(kb)
    if folder is None:
        return None
    file = folder / "notes" / "comments.json"
    if str(kb) in page_data.stored_json(STORE):
        with records.LOCK, page_data.changed_json(STORE) as state:
            joined = records.merged({}, records.read(file), with_every_collection(state.get(str(kb)) or {}))
            records.write(file, records.text_of(joined))
            if records.read(file) == joined:
                state.pop(str(kb), None)
    return file


def stored_collections(kb: Path) -> dict[str, dict]:
    file = record_file(kb)
    if file:
        return with_every_collection(records.read(file))
    return with_every_collection(page_data.stored_json(STORE).get(str(kb)) or {})


def change_collections(kb: Path, change: Callable[[dict[str, dict]], object]) -> None:
    """Run `change` on the collections of the KB and save them."""
    file = record_file(kb)
    if file:
        with records.LOCK:
            collections = with_every_collection(records.read(file))
            change(collections)
            records.write(file, records.text_of(collections))
        return
    with page_data.changed_json(STORE) as state:
        state[str(kb)] = with_every_collection(state.get(str(kb)) or {})
        change(state[str(kb)])


def read(kb: Path, notes: Notes | None = None) -> dict[str, dict]:
    """The collections, with the present path and id of each commented note. Each comment also says whether its side no longer has
    the note (`is_gone`), whether the note is private (`is_private`) and whether the comment is out of the agent's reach
    (`is_closed`)."""
    collections, notes = stored_collections(kb), notes or Notes(kb)
    new_place_by_id = {}
    for comment_id, comment in collections["comments"].items():
        is_gone = False
        if not notes.is_private(comment["path"]):
            path = notes.path_of(comment)
            is_gone = path is None
            place = comment if path is None else {"path": path, "note": notes.id_at(comment["side"], path) or comment.get("note", "")}
            if any(comment.get(part) != place.get(part) for part in ("path", "note")):
                new_place_by_id[comment_id] = place
                comment = {**comment, **place}
        is_private = notes.is_private(comment["path"])
        is_answered = page_data.is_answered(collections, "comments", comment_id)
        collections["comments"][comment_id] = {**comment, "is_gone": is_gone, "is_private": is_private,
                                               "is_closed": is_private or is_gone and not is_answered}
    if new_place_by_id:
        def follow_notes(stored: dict[str, dict]) -> None:
            for comment_id in new_place_by_id.keys() & stored["comments"].keys():
                stored["comments"][comment_id].update(new_place_by_id[comment_id])

        change_collections(kb, follow_notes)
    return collections


def write(kb: Path, collection: str, doc_id: str | None, operation: str, doc: object, notes: Notes | None = None) -> None:
    """Apply one operation of `page_data.apply`, for the KB screen."""
    if collection not in COLLECTIONS:
        raise page_data.Invalid(f"The collection must be one of {', '.join(COLLECTIONS)}.")
    if collection == "comments" and isinstance(doc, dict) and operation in ("add", "set"):
        doc = {part: doc[part] for part in STORED_PARTS if part in doc}
        if doc.get("side") not in SIDES or not isinstance(doc.get("path"), str):
            raise page_data.Invalid("The comment must name a note of My KB or of AI KB.")
        if operation == "add":
            doc = on_present_note(doc, notes or Notes(kb))
    change_collections(kb, lambda collections: page_data.apply(collections, collection, doc_id, operation, doc))


def on_present_note(comment: dict, notes: Notes) -> dict:
    """A new comment, with the present path and id of its note."""
    side = comment["side"]
    folder = notes.folder_by_side[side]
    path = notes.path_of(comment) if kb_module.inside(folder, folder / comment["path"]) else None
    if path is None or not path.casefold().endswith(".md") or kb_version.is_hidden(path):
        raise page_data.Invalid("This note is no longer in the KB.")
    if notes.is_private(path):
        raise page_data.Invalid("This note is private, so the agent would never read the comment.")
    return {**comment, "path": path, "note": notes.id_at(side, path) or ""}


def follow(kb: Path, steps: Iterable[Step]) -> None:
    """Follow the notes that the steps of a change renamed or moved, alone or with their folder. A comment on a deleted note
    keeps the path, where an undo puts the note back."""
    moves = [step for step in steps if isinstance(step, Move)]
    if not moves or not stored_collections(kb)["comments"]:
        return
    folder_by_side = Notes(kb).folder_by_side

    def follow_moves(collections: dict[str, dict]) -> None:
        for comment in collections["comments"].values():
            folder = folder_by_side[comment["side"]]
            for move in moves:
                file = folder / comment["path"]
                if file.is_relative_to(move.source) and move.destination.is_relative_to(folder):
                    comment["path"] = (move.destination / file.relative_to(move.source)).relative_to(folder).as_posix()

    change_collections(kb, follow_moves)


def threads_for_agent() -> list[dict]:
    """The comments on the connected KB that the agent may read, each with its `id`, the `file` of its note and its `thread`."""
    kb = kb_module.connected()
    if kb is None or not stored_collections(kb)["comments"]:
        return []
    notes = Notes(kb)
    collections = read(kb, notes)
    return [{**comment, "id": comment_id, "file": str(notes.folder_by_side[comment["side"]] / comment["path"]),
             "thread": page_data.thread(collections, comment_id)}
            for comment_id, comment in collections["comments"].items() if not comment["is_closed"]]


def answer(comment_id: str, text: str) -> bool:
    """Write the agent's answer and return whether the comment exists."""
    kb = kb_module.connected()
    if kb is None or comment_id not in stored_collections(kb)["comments"]:
        return False
    reply = {"comment": comment_id, "role": "agent", "text": text, "at": corrections.now()}
    change_collections(kb, lambda collections: page_data.apply(collections, "replies", None, "add", reply))
    return True
