"""The search of the text of the notes on the knowledge base (KB) screen: every place that holds the user's words.

The search above the tree (`KBSides.search`) finds a file, with one passage each. This one reads like the search of Obsidian: it lists
each passage of each note, and the screen opens the note at the passage the user picks. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
import unicodedata

import kb as kb_module
import note_text
from kb_compare import AI, MINE, Comparison
from kb_version import Version, name_of

# More passages than anyone reads, and few enough for the screen to draw at once.
MAX_PASSAGES = 500
PASSAGE_CHARS = 160
CHARS_BEFORE_MATCH = 40
# Words between quotes are one phrase. A quote without its pair counts for nothing.
TERM = re.compile(r'"([^"]+)"|([^\s"]+)')


def terms_of(query: str) -> list[str]:
    return [term for phrase, word in TERM.findall(query) if (term := (phrase or word).strip())]


def pattern_of(terms: list[str]) -> re.Pattern[str]:
    """Any of the terms, whatever the case and the encoding of its accents, the longest first."""
    spellings = {unicodedata.normalize(form, term) for term in terms for form in ("NFC", "NFD")}
    return re.compile("|".join(re.escape(spelling) for spelling in sorted(spellings, key=len, reverse=True)), re.IGNORECASE)


def length_in_browser(text: str) -> int:
    """The length JavaScript gives the text: an emoji counts for two."""
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def parts_to_search(version: Version, path: str) -> dict[str, str]:
    """The texts of a file a reader sees, by the part of the note: for a page its words alone."""
    text = version.text(path)
    if note_text.is_html(path):
        return {"page": note_text.words_of_html(text)}
    text_by_part = {part: note_text.part_of(path, text, part) for part in note_text.PARTS}
    return {part: ", ".join(written) if isinstance(written, list) else str(written) for part, written in text_by_part.items()}


def passages_of(line: str, pattern: re.Pattern[str]) -> list[dict]:
    """The passages of a line around its matches. A long paragraph is one line: matches far from each other take a passage each."""
    passages: list[dict] = []
    end = 0
    for match in pattern.finditer(line):
        if passages and match.end() <= end:
            passages[-1]["matches"].append(match)
            continue
        first_char = match.start() - CHARS_BEFORE_MATCH
        start = 0 if first_char <= 0 else line.find(" ", first_char, match.start()) + 1 or first_char
        end = max(start + PASSAGE_CHARS, match.end())
        passages.append({"start": start, "end": end, "matches": [match]})
    return [shown_passage(line, **passage) for passage in passages]


def shown_passage(line: str, start: int, end: int, matches: list[re.Match[str]]) -> dict:
    """A passage as the screen draws it. `pieces` alternates the text around the matches and the matches, from the text before the
    first; `column` and `length` give the place of the first match in the line."""
    pieces, position = [], start
    for match in matches:
        pieces += [line[position:match.start()], match.group()]
        position = match.end()
    # A passage starts and ends at a word.
    if end < len(line) and not line[end].isspace():
        end = line.rfind(" ", position, end) + 1 or end
    pieces.append(line[position:end])
    pieces[0] = ("…" if start else "") + pieces[0].lstrip()
    pieces[-1] = pieces[-1].rstrip() + ("…" if end < len(line.rstrip()) else "")
    return {"column": length_in_browser(line[:matches[0].start()]), "length": length_in_browser(matches[0].group()), "pieces": pieces}


def search_text(comparison: Comparison, query: str) -> dict:
    """The notes whose text holds the query, by name: `{notes, n_of_matches, is_cut}`. Each has all its `passages`, with the part of the
    note and the line. Every term is in the text or in the name of the note, and at least one is in the text. AI KB adds the notes
    My KB lacks. `is_cut` says that the passages past `MAX_PASSAGES` are left out."""
    terms = terms_of(query)
    if not terms:
        return {"notes": [], "n_of_matches": 0, "is_cut": False}
    pattern, comparable_terms = pattern_of(terms), [kb_module.comparable(term) for term in terms]
    only_agents = [pair.ai for pair in comparison.pair_by_key.values() if not pair.mine]
    files = [(MINE, path) for path in comparison.version_by_side[MINE].files] + [(AI, path) for path in only_agents]
    files.sort(key=lambda file: (kb_module.comparable(name_of(kb_module.shown_path(file[1]))), file[1]))
    notes, n_of_matches, n_of_passages = [], 0, 0
    for side, path in files:
        version = comparison.version_by_side[side]
        if not version.is_note(path):
            continue
        text_by_part = parts_to_search(version, path)
        words = kb_module.comparable("\n".join([name_of(kb_module.shown_path(path)), *text_by_part.values()]))
        if not all(term in words for term in comparable_terms):
            continue
        passages = [{"part": part, "line": number, **passage} for part, text in text_by_part.items()
                    for number, line in enumerate(text.split("\n"), 1) for passage in passages_of(line, pattern)]
        if not passages:
            continue
        n_of_note_matches = sum(len(passage["pieces"]) // 2 for passage in passages)
        n_of_matches += n_of_note_matches
        shown_passages = passages[:max(0, MAX_PASSAGES - n_of_passages)]
        n_of_passages += len(passages)
        if shown_passages:
            notes.append({"key": comparison.key_by_path_by_side[side][path], "side": side, "path": path,
                          "n_of_matches": n_of_note_matches, "passages": shown_passages})
    return {"notes": notes, "n_of_matches": n_of_matches, "is_cut": n_of_passages > MAX_PASSAGES}
