"""The notes the agent writes for itself in its branch of the KB, and the limits of `hooks/kb/rules.md` code can measure.

Two kinds of note are the agent's own: the know-how on a kind of job, whose `summary` opens with "Know-how", and the
`0-resources` note, the list of a field's resources. Every other note of the branch is the user's, or a change the
agent proposes to the user.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import kb  # noqa: E402

KNOW_HOW, RESOURCES = "know-how", "resources"
RESOURCES_NAME = "0-resources.md"
MAX_KNOW_HOW_WORDS = 200
MAX_USE_WORDS = 12
TOO_LONG = ("The note has {n_of_words} words, and a know-how note at most {limit}: keep the criteria that change the most "
            "choices of the next job.")
LONG_USES = "{n_of_uses} uses run past {limit} words, the longest first: {resources}."
MAX_NAMED_RESOURCES = 5
FENCED_CODE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
# A wikilink shows its alias, or the last part of its path; a link shows its text.
WIKILINK = re.compile(r"!?\[\[(?:[^\[\]|]*\\?\|)?([^\[\]|]*)\]\]")
LINK = re.compile(r"!?\[([^\[\]]*)\]\([^()\s]*(?:\([^()\s]*\)[^()\s]*)*\)")
BARE_ADDRESS = re.compile(r"https?://\S+")
COLUMN_BREAK = re.compile(r"(?<!\\)\|")
TABLE_RULE = re.compile(r"[\s:|-]+")


def kind_of(note: Path) -> str:
    """`KNOW_HOW` or `RESOURCES` for a note the agent wrote for itself in its branch of the KB, else an empty string."""
    connected_kb = kb.connected()
    if connected_kb is None or note.suffix != ".md" or not note.is_file():
        return ""
    if not note.resolve().is_relative_to(ai_copy.copy_path(connected_kb.resolve())):
        return ""
    if note.name == RESOURCES_NAME:
        return RESOURCES
    note_summary = str(kb.frontmatter(note.read_text(encoding="utf-8", errors="replace")).get("summary") or "")
    return KNOW_HOW if note_summary.casefold().startswith(KNOW_HOW) else ""


def n_of_words(markdown: str) -> int:
    """The words a reader sees: the frontmatter, the code and the addresses are left out."""
    text = FENCED_CODE.sub("", kb.FRONTMATTER.sub("", markdown))
    text = LINK.sub(r"\1", WIKILINK.sub(lambda link: link.group(1).rpartition("/")[2], text))
    return sum(1 for word in BARE_ADDRESS.sub("", text).split() if re.search(r"\w", word))


def uses(markdown: str) -> list[tuple[str, str]]:
    """The resource and its use, the first two cells of each row of the note's tables."""
    uses_in_order, is_in_table = [], False
    for line in kb.FRONTMATTER.sub("", markdown).splitlines():
        if not line.lstrip().startswith("|"):
            is_in_table = False
        elif TABLE_RULE.fullmatch(line):
            is_in_table = True
        elif is_in_table:
            cells = [cell.strip() for cell in COLUMN_BREAK.split(line.strip().removeprefix("|"))]
            if len(cells) > 1:
                uses_in_order.append((LINK.sub(r"\1", cells[0]), cells[1]))
    return uses_in_order


def measured_faults(markdown: str, kind: str) -> list[str]:
    """The limits a note of this kind exceeds, each worded for the agent."""
    if kind == KNOW_HOW:
        n_of_note_words = n_of_words(markdown)
        if n_of_note_words <= MAX_KNOW_HOW_WORDS:
            return []
        return [TOO_LONG.format(n_of_words=n_of_note_words, limit=MAX_KNOW_HOW_WORDS)]
    long_uses = sorted(((n_of_words(use), resource) for resource, use in uses(markdown)
                        if n_of_words(use) > MAX_USE_WORDS), reverse=True)
    if not long_uses:
        return []
    resources_by_length = ", ".join(f"{resource} ({n_of_use_words})"
                                    for n_of_use_words, resource in long_uses[:MAX_NAMED_RESOURCES])
    return [LONG_USES.format(n_of_uses=len(long_uses), limit=MAX_USE_WORDS, resources=resources_by_length)]
