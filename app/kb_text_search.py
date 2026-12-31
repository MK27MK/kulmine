"""The search of the text of the notes on the knowledge base (KB) screen (`text_search.py`).

The search above the tree (`KBSides.search`) finds a file, with one passage each. This one lists each passage of each note, and the
screen opens the note at the passage the user picks. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

from collections.abc import Iterator

import kb as kb_module
import note_text
import text_search
from kb_compare import AI, MINE, Comparison
from kb_version import Version, name_of


def parts_to_search(version: Version, path: str) -> dict[str, str]:
    """The texts of a file a reader sees, by the part of the note: for a page its words alone."""
    text = version.text(path)
    if note_text.is_html(path):
        return {"page": note_text.words_of_html(text)}
    text_by_part = {part: note_text.part_of(path, text, part) for part in note_text.PARTS}
    return {part: ", ".join(written) if isinstance(written, list) else str(written) for part, written in text_by_part.items()}


def notes_to_search(comparison: Comparison) -> Iterator[tuple[dict, str, dict[str, str]]]:
    """The notes of My KB and the ones only AI KB has, by name, as `text_search.search_files` takes them."""
    only_agents = [pair.ai for pair in comparison.pair_by_key.values() if not pair.mine]
    files = [(MINE, path) for path in comparison.version_by_side[MINE].files] + [(AI, path) for path in only_agents]
    files.sort(key=lambda file: (kb_module.comparable(name_of(kb_module.shown_path(file[1]))), file[1]))
    for side, path in files:
        version = comparison.version_by_side[side]
        if version.is_note(path):
            yield ({"key": comparison.key_by_path_by_side[side][path], "side": side, "path": path},
                   name_of(kb_module.shown_path(path)), parts_to_search(version, path))


def search_text(comparison: Comparison, query: str) -> dict:
    return text_search.search_files(notes_to_search(comparison), query)
