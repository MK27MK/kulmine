"""The search of the text of a group of files: every place that holds the user's words, as in Obsidian. The knowledge base (KB)
screen searches the notes with it (`kb_text_search.py`), and the Context and Architecture screens the files under review.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections.abc import Iterable
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "self-improvement" / "instructing-agents" / "scripts"))
import approvals  # noqa: E402
from kb import comparable  # noqa: E402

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


def search_files(files: Iterable[tuple[dict, str, dict[str, str]]], query: str) -> dict:
    """The files whose text holds the query, in the given order: `{files, n_of_matches, is_cut}`. Each of `files` is the fields that
    identify it, its name and its text by part. Each file found has its fields and all its `passages`, with the part of the file and
    the line. Every term is in the text or in the name of the file, and at least one is in the text. `is_cut` says that the passages
    past `MAX_PASSAGES` are left out."""
    terms = terms_of(query)
    if not terms:
        return {"files": [], "n_of_matches": 0, "is_cut": False}
    pattern, comparable_terms = pattern_of(terms), [comparable(term) for term in terms]
    found_files, n_of_matches, n_of_passages = [], 0, 0
    for identity, name, text_by_part in files:
        words = comparable("\n".join([name, *text_by_part.values()]))
        if not all(term in words for term in comparable_terms):
            continue
        passages = [{"part": part, "line": number, **passage} for part, text in text_by_part.items()
                    for number, line in enumerate(text.split("\n"), 1) for passage in passages_of(line, pattern)]
        if not passages:
            continue
        n_of_file_matches = sum(len(passage["pieces"]) // 2 for passage in passages)
        n_of_matches += n_of_file_matches
        shown_passages = passages[:max(0, MAX_PASSAGES - n_of_passages)]
        n_of_passages += len(passages)
        if shown_passages:
            found_files.append({**identity, "n_of_matches": n_of_file_matches, "passages": shown_passages})
    return {"files": found_files, "n_of_matches": n_of_matches, "is_cut": n_of_passages > MAX_PASSAGES}


def search_review(store: approvals.Store, query: str, is_harness: bool) -> dict:
    """The passages of the harness files, or of the glossary and the other files of the project context. A part is a section or a
    term, by its key, and its text starts with its heading."""
    text_by_part_by_path: dict[str, dict[str, str]] = {}
    for path, key, heading, text in store.searched_parts(is_harness):
        text_by_part_by_path.setdefault(path, {})[key] = text if key == approvals.TOP else f"{heading}\n{text}"
    return search_files((({"key": path, "path": path}, Path(path).name, text_by_part)
                         for path, text_by_part in text_by_part_by_path.items()), query)
