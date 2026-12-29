"""The notes the agent writes for itself in its branch of the KB, and the limits code can measure,
from `learning/kb-skill.md` and `kb/resources.md` of the self-improvement skill.

Two kinds of note are the agent's own: the KB skill, which teaches an agent to carry out one kind of task, and the
`0-resources` note, the list of a field's resources. Every other note of the branch is the user's, or a change the
agent proposes to the user. A KB skill is a skill in the Agent Skills format, `skills/<name>/SKILL.md`, with a text of
any length and structure.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import kb  # noqa: E402
import note_text  # noqa: E402

KB_SKILL, RESOURCES = "KB skill", "resources"
MAX_DESCRIPTION_WORDS = 30
MAX_USE_WORDS = 12
# Each fault opens with the id of the rule it breaks.
OLD_FORM = ("KB001 The note has the old form of a KB skill: run `kulmine kb ai skills`, which moves every old one to "
            f"`{kb.SKILLS}/<name>/{kb.SKILL_FILE}`, and write its description.")
WRONG_PLACE = f"KB001 A KB skill is `{kb.SKILLS}/<name>/{kb.SKILL_FILE}`, at the top of the KB: move this one there."
WRONG_NAME = ("KB001 The `name` in the frontmatter is \"{name}\": make it the name of the note's folder, \"{folder}\", in small letters, "
              "digits and single hyphens, 64 characters at most.")
WRONG_DESCRIPTION = ("KB003 The `description` is \"{description}\": write one sentence of at most {limit} words that opens with \"Use when\" "
                     "and says for which tasks to read the note.")
OTHER_FIELDS = ("KB005 The Agent Skills format has no field {fields}: put each under `metadata`, as a string.")
MISSING_NOTES = "KB009 These links lead to no note: {targets}. Write each note first, or remove its link."
LONG_USES = "KB018 {n_of_uses} uses run past {limit} words, the longest first: {resources}."
MAX_NAMED_RESOURCES = 5
SKILL_NAME = re.compile(r"[^\W_A-Z]+(?:-[^\W_A-Z]+)*")
# The fields of the format (https://agentskills.io/specification).
SKILL_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
FENCED_CODE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
# A wikilink shows its alias, or the last part of its path; a link shows its text.
WIKILINK = re.compile(r"!?\[\[(?:[^\[\]|]*\\?\|)?([^\[\]|]*)\]\]")
LINK = re.compile(r"!?\[([^\[\]]*)\]\([^()\s]*(?:\([^()\s]*\)[^()\s]*)*\)")
BARE_ADDRESS = re.compile(r"https?://\S+")
COLUMN_BREAK = re.compile(r"(?<!\\)\|")
TABLE_RULE = re.compile(r"[\s:|-]+")


def kind_of(note: Path) -> str:
    """`KB_SKILL` or `RESOURCES` for a note the agent wrote for itself in its branch of the KB, else an empty string."""
    connected_kb = kb.connected()
    if connected_kb is None or note.suffix != ".md" or not note.is_file():
        return ""
    copy = ai_copy.copy_path(connected_kb.resolve())
    if not note.resolve().is_relative_to(copy):
        return ""
    if note.name == kb.RESOURCES:
        return RESOURCES
    if note.name == kb.SKILL_FILE:
        return KB_SKILL
    # The agent's own among the notes in the old form.
    note_summary = str(kb.frontmatter(note.read_text(encoding="utf-8", errors="replace")).get("summary") or "")
    return KB_SKILL if note_summary.casefold().startswith("know-how") else ""


def is_users(markdown: str) -> bool:
    """Whether the user wrote the text of this KB skill: the agent keeps their words."""
    return note_text.metadata_of(note_text.split_fields(markdown)[0]).get("author") == note_text.AUTHOR_USER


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


def missing_notes(markdown: str, note: str, copy: Path) -> list[str]:
    """The targets of the note's links that lead to no note or file of the AI copy."""
    text = kb.CODE.sub("", kb.FRONTMATTER.sub("", markdown))
    targets = dict.fromkeys(link[1].strip() for link in kb.WIKILINK.finditer(text) if not link[0].startswith("!"))
    notes_by_name = kb.note_index(copy, every_folder=True) if targets else {}
    return [target for target in targets if kb.link_destination(target, note, notes_by_name) is None
            and not kb.files_named(copy, target.rpartition("/")[2])]


def format_faults(markdown: str, note: str) -> list[str]:
    """The faults against the Agent Skills format, and in the description kulmine keeps short."""
    if Path(note).name != kb.SKILL_FILE:
        return [OLD_FORM]
    if not kb.is_skill_file(note):
        return [WRONG_PLACE]
    folder, fields = Path(note).parent.name, note_text.split_fields(markdown)[0]
    name = next((kb.unquote(lines[0].partition(":")[2]) for key, lines in fields if key == "name"), "")
    description = str(note_text.part_of(note, markdown, "summary"))
    faults = []
    if name != folder or not SKILL_NAME.fullmatch(name) or len(name) > 64:
        faults.append(WRONG_NAME.format(name=name, folder=folder))
    if not description.startswith("Use when ") or len(description.split()) > MAX_DESCRIPTION_WORDS:
        faults.append(WRONG_DESCRIPTION.format(description=description, limit=MAX_DESCRIPTION_WORDS))
    if other_fields := [f"`{key}`" for key, _ in fields if key and key not in SKILL_FIELDS]:
        faults.append(OTHER_FIELDS.format(fields=", ".join(other_fields)))
    return faults


def kb_skill_faults(markdown: str, note: str, copy: Path) -> list[str]:
    """The faults code finds in a KB skill, at the path `note` in the AI copy."""
    faults = format_faults(markdown, note)
    if is_users(markdown):
        return faults
    if missing := missing_notes(markdown, note, copy):
        faults.append(MISSING_NOTES.format(targets=", ".join(f"`{target}`" for target in missing)))
    return faults


def measured_faults(markdown: str, kind: str, note: str, copy: Path) -> list[str]:
    """The faults code finds in a note of this kind at the path `note` in the AI copy, each worded for the agent."""
    if kind == KB_SKILL:
        return kb_skill_faults(markdown, note, copy)
    long_uses = sorted(((n_of_words(use), resource) for resource, use in uses(markdown)
                        if n_of_words(use) > MAX_USE_WORDS), reverse=True)
    if not long_uses:
        return []
    resources_by_length = ", ".join(f"{resource} ({n_of_use_words})"
                                    for n_of_use_words, resource in long_uses[:MAX_NAMED_RESOURCES])
    return [LONG_USES.format(n_of_uses=len(long_uses), limit=MAX_USE_WORDS, resources=resources_by_length)]
