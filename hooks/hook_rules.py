"""The rules kulmine checks, each with an id, like the code a linter gives each of its rules.

A rule is a passage of a harness file of kulmine, in `rules/`, `skills/` or `agents/`: a paragraph, a bullet or a table row
that ends with its id, as in "Don't use em dashes. `TEXT014`". The passage is the only copy of the rule. The id names it
everywhere else:

- a hook cites it in the feedback for the agent, and that citation tells the web app's list (`app/architecture.py`) that
  code checks the rule;
- a model judge reads the ids with the rules and names the broken rule by its id (`hooks/judge/judges.py`);
- the rules an agent gets at the start of a session go without ids: only the feedback needs them.

A passage without an id has no check. An id stays with its rule when the rule is reworded or moved, since old feedback and logs
cite it. A new rule takes the number after the highest one of its group, and the number of a deleted rule stays unused.
`hooks/test_hook_rules.py` checks the ids against the hooks.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"\b[A-Z]{2,}\d{3}\b")
# The line of a rule: its text, then its id in backticks, then the bar that closes a table row.
RULE = re.compile(r"^(?:[-|] )?(?P<text>.+) `(?P<id>[A-Z]{2,}\d{3})`(?: \|)?$", re.M)
ID_MARK = re.compile(r" `[A-Z]{2,}\d{3}`(?=(?: \|)?$)", re.M)
FILE_LINK = re.compile(r"(?<!`)\[([^\]]+)\]\([^)\s]+\)")
# The rules that several scripts read, each as a source (`source_text`).
COMMITS = "rules/git.md"
NAMING = "rules/naming.md"
REPLIES = "rules/replies.md"
WRITING = "rules/writing.md"


def rules_files() -> list[Path]:
    return sorted(file for folder in ("rules", "skills", "agents") for file in (ROOT / folder).rglob("*.md"))


def without_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def source_text(source: str) -> str:
    """The text of `source`, a file of the plugin such as `rules/git.md`, without frontmatter. After a `#` the source
    names a heading: the text is its section, up to the next heading of the same or a higher level."""
    path, _, section = source.partition("#")
    text = without_frontmatter((ROOT / path).read_text(encoding="utf-8")).strip()
    if section:
        heading = re.search(rf"^(#+) {re.escape(section)}$", text, re.M)
        if not heading:
            return ""
        level = len(heading.group(1))
        next_heading = re.compile(rf"^#{{1,{level}}} ", re.M).search(text, heading.end())
        text = text[heading.start():next_heading.start() if next_heading else len(text)].strip()
    return text


def text_below_heading(source: str) -> str:
    """The text of `source` (`source_text`) without its first heading, for a hook that hands the agent its rules."""
    return without_ids(source_text(source)).partition("\n\n")[2].strip()


def ids_in(source: str) -> list[str]:
    """The ids of the rules in `source` (`source_text`), in order."""
    return [rule["id"] for rule in RULE.finditer(source_text(source))]


def without_ids(text: str) -> str:
    return ID_MARK.sub("", text)


def rule_text(rule: re.Match) -> str:
    """The text of a rule `RULE` found, as it reads outside its file: the first cell of a table row is its subject, "Code
    block: 12 lines", and a link leaves only its words, since its path starts from the file."""
    text = FILE_LINK.sub(r"\1", rule["text"])
    return text.replace(" | ", ": ") if rule[0].startswith("| ") else text


def text_of(rule_id: str) -> str:
    """The text of a rule, or "" when no file has it: the user may disable a rule in the web app."""
    for rules_file in rules_files():
        for rule in RULE.finditer(rules_file.read_text(encoding="utf-8")):
            if rule["id"] == rule_id:
                return rule_text(rule)
    return ""


def cited_ids(script: Path) -> set[str]:
    """The ids of the rules the code of a hook's script checks: it cites each in its feedback. The prompts of the judges name
    ids for the model alone."""
    return set() if script.name == "judges.py" else set(ID.findall(script.read_text(encoding="utf-8")))
