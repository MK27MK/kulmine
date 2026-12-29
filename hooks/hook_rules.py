"""The rules of the hooks, each with an id, like the code a linter gives each of its rules.

A rule is one bullet of a hook's `rules.md` and opens with its id: "- `TEXT014` Don't use em dashes." The bullet is the only
copy of the rule. The id names it everywhere else:

- a hook cites it in the feedback for the agent, and that citation tells the web app's list (`app/architecture.py`) that
  code checks the rule;
- a model judge reads the ids with the rules and names the broken rule by its id (`hooks/judge/judges.py`);
- the rules an agent gets at the start of a session go without ids: only the feedback needs them.

An id stays with its rule when the rule is reworded or moved, since old feedback and logs cite it. A new rule takes the number
after the highest one of its group, and the number of a deleted rule stays unused. `hooks/test_hook_rules.py` checks the ids
against the hooks.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"\b[A-Z]{2,}\d{3}\b")
# The bullet of a rule: its id in backticks, then its text.
RULE = re.compile(r"^- `(?P<id>[A-Z]{2,}\d{3})` (?P<text>.+)$", re.M)
# The rules that several scripts read, each as a source (`source_text`).
CHAT = "hooks/chat/rules.md"
COMMITS = "hooks/git/rules.md#Commits"
WRITING = "hooks/writing/rules.md#Writing"
CODING = "hooks/writing/rules.md#Coding"


def rules_files() -> list[Path]:
    return sorted((ROOT / "hooks").glob("*/rules.md"))


def without_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def source_text(source: str) -> str:
    """The text of `source`, a file of the plugin such as `hooks/git/rules.md`, without frontmatter. After a `#` the source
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
    return source_text(source).partition("\n\n")[2].strip()


def ids_in(source: str) -> list[str]:
    """The ids of the rules in `source` (`source_text`), in order."""
    return [rule["id"] for rule in RULE.finditer(source_text(source))]


def without_ids(text: str) -> str:
    return RULE.sub(r"- \g<text>", text)


def text_of(rule_id: str) -> str:
    """The text of a rule, or "" when no hook has it: the user may disable a rule in the web app."""
    for rules_file in rules_files():
        for rule in RULE.finditer(rules_file.read_text(encoding="utf-8")):
            if rule["id"] == rule_id:
                return rule["text"]
    return ""


def cited_ids(script: Path) -> set[str]:
    """The ids of the rules the code of a hook's script checks: it cites each in its feedback. The prompts of the judges name
    ids for the model alone."""
    return set() if script.name == "judges.py" else set(ID.findall(script.read_text(encoding="utf-8")))
