"""The approvals of a file or a section after a rename. The state keeps each approved text under the path of its file and the
key of its section, the headings that lead to it, so a rename leaves the text under a name nobody looks up.

An approval follows its text: `new_paths` finds the file that has the words of one that is gone, as git finds a rename, and
`new_keys` finds the section of a file that has the words approved under a key. The words decide, so an approved text that
changed along with its name is found too, and the screen shows it beside the new one. Standard library only, Python 3.9 or
later.
"""

from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher

from file_sections import HEADING, SEPARATOR, Section, normal

# The share of the approved words that the new name must still have: git asks the same of a renamed file.
MIN_SHARE = 0.5
# With fewer words, two sections may read the same by chance.
MIN_WORDS_OF_ITS_OWN = 8


def body(text: str) -> str:
    """The text of a section without its heading."""
    first_line, _, rest = text.partition("\n")
    return normal(rest if HEADING.match(first_line) else text)


def share_of_lines(approved_texts: list[str], source: str) -> float:
    """The share of the approved lines, by their length, that the file has."""
    approved_lines = Counter(line.strip() for text in approved_texts for line in text.splitlines() if line.strip())
    kept_lines = approved_lines & Counter(line.strip() for line in source.splitlines())
    n_of_approved_characters = sum(len(line) * count for line, count in approved_lines.items())
    return sum(len(line) * count for line, count in kept_lines.items()) / n_of_approved_characters if n_of_approved_characters else 0


def share_of_words(approved_text: str, text: str) -> float:
    """The share of the approved words that the text has, in the same order."""
    approved_words = approved_text.split()
    blocks = SequenceMatcher(None, approved_words, text.split(), autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) / len(approved_words) if approved_words else 0


def pairs_by_share(share_by_pair: dict[tuple[str, str], float]) -> dict[str, str]:
    """The new name of each old one: the pairs that share the most come first, and each name serves once."""
    new_by_old: dict[str, str] = {}
    for (old, new), share in sorted(share_by_pair.items(), key=lambda pair_and_share: -pair_and_share[1]):
        if share >= MIN_SHARE and old not in new_by_old and new not in new_by_old.values():
            new_by_old[old] = new
    return new_by_old


def new_paths(approved_texts_by_path: dict[str, list[str]], source_by_path: dict[str, str]) -> dict[str, str]:
    """The new path of each file that is gone, from the texts approved in it and the files without approvals."""
    return pairs_by_share({(old_path, path): share_of_lines(approved_texts, source)
                           for old_path, approved_texts in approved_texts_by_path.items()
                           for path, source in source_by_path.items()})


def new_keys(approved_text_by_key: dict[str, str], found_sections: list[Section]) -> dict[str, str]:
    """The new key of each approved text that belongs to a section of the file under another key."""
    section_by_key = {section.key: section for section in found_sections}
    settled_keys = {key for key, text in approved_text_by_key.items()
                    if key in section_by_key and body(text) == body(section_by_key[key].text)}
    left_text_by_key = {key: text for key, text in approved_text_by_key.items() if key not in settled_keys}
    new_by_old: dict[str, str] = {}

    def free_sections() -> list[Section]:
        return [section for section in found_sections if section.key not in settled_keys and section.key not in new_by_old.values()]

    # The same text under another name. A text whose key still names a section moves only when it is clearly the same.
    for is_heading_kept in (True, False):
        for old_key, text in left_text_by_key.items():
            is_clear = old_key not in section_by_key or len(body(text).split()) >= MIN_WORDS_OF_ITS_OWN
            if old_key in new_by_old or not (is_heading_kept or body(text) and is_clear):
                continue
            same_section = next((section for section in free_sections() if section.key != old_key and (
                normal(text) == section.text if is_heading_kept else body(text) == body(section.text))), None)
            if same_section:
                new_by_old[old_key] = same_section.key
    # A text that changed stays under its key while the file has it.
    settled_keys |= {key for key in left_text_by_key if key in section_by_key and key not in new_by_old
                     and key not in new_by_old.values()}
    lost_text_by_key = {key: text for key, text in left_text_by_key.items() if key not in section_by_key and key not in new_by_old}
    if lost_text_by_key:
        # A renamed heading renames the keys of the sections under it.
        new_parent_by_old = {**{parent(old_key): parent(new_key) for old_key, new_key in new_by_old.items()}, **new_by_old}
        for old_key in lost_text_by_key:
            heading = old_key.rpartition(SEPARATOR)[2]
            new_key = f"{new_parent_by_old.get(parent(old_key), '')}{SEPARATOR}{heading}"
            if any(section.key == new_key for section in free_sections()):
                new_by_old[old_key] = new_key
        new_by_old.update(pairs_by_share({
            (old_key, section.key): share_of_words(body(text), body(section.text))
            for old_key, text in lost_text_by_key.items() if old_key not in new_by_old for section in free_sections()}))
    return new_by_old


def parent(key: str) -> str:
    return key.rpartition(SEPARATOR)[0]
