#!/usr/bin/env python3
"""Tell the agent which context no person has approved, when it reads it and when a session starts with it.

Context and its review status come from `skills/self-improvement/instructing-agents/scripts/approvals.py`: the sections of the project's
markdown files and the terms of its glossary, each approved by a person in kulmine's web app or not. For a section with some
approved elements (a paragraph, a list item, a table row) the hook names the others. The guide that
unreviewed context is a proposal lives in `rules/judgment.md`; this hook supplies the data, and
`deny_approval_writes.py` keeps the agent from approving.

`SessionStart` and `SubagentStart`: the unreviewed sections of `PRODUCT.md` (`PRODUCT`), whose text reaches the agent without
a read. The project's `CLAUDE.md` or `AGENTS.md` imports it, and `hooks/guides/inject_guides.py` hands out its Scale section.
`PostToolUse`:

- on `Read`, and on `Bash` for each file a command names to print it (`cat`, `head`, `sed -n`, as `hooks/shell.py`
  reads them): the unreviewed sections of the file just read, with the approved text of the changed ones. A command that
  prints a file and then fails arrives as `PostToolUseFailure`.
- on `Bash` for each section whose text the output holds (`printed_sections`), since a command can print a file without
  naming it: `cat $(git ls-files)`, `xargs cat`, `git show`, `grep -rn`.
- on a Linear `RetrieveEntities`, or `get_issue` on a server with the older tools: when the agent acts in Linear as its
  own user (`kulmine linear --agent`), which of the issues read that user wrote with no person's edit since
  (`skills/config/scripts/linear.py`).

Context read through Grep is not seen.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "self-improvement" / "instructing-agents" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "config" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import approvals  # noqa: E402
import linear  # noqa: E402
import shell  # noqa: E402

APPROVED_TEXT_LIMIT = 600
MAX_NAMED_SECTIONS = 8
MAX_NAMED_ELEMENTS = 8
MAX_NAMES_LENGTH = 800
MAX_LISTING_LENGTH = 4_000
MAX_APPROVED_TEXTS = 10
# Claude Code shows the agent only the beginning of a text past 10,000 characters.
MAX_MARK_LENGTH = 9_800
STATE_BY_STATUS = {"changed": "changed since its approval", "new": "never approved", "removed": "approved, then deleted"}
PRODUCT = "PRODUCT.md"
# The characters of a line that tell its document from the others: files that share a phrase hold fewer in common.
N_OF_MATCHED_CHARACTERS = 40
READ_ISSUE = re.compile(r"^mcp__linear-(?P<workspace>[\w-]+)__(get_issue|RetrieveEntities)$")
ISSUE_URL = re.compile(r"/issue/([A-Za-z0-9]+-\d+)")

READ = "kulmine context review: in `{path}`, a person has not approved the current text of {listing}."
ISSUE = ("kulmine context review: your own Linear user wrote {issue} and no person has edited its description "
         "since, so no person has approved it.")


def is_partly_approved(section: dict) -> bool:
    return any(element["status"] == "approved" for element in section.get("elements", []))


def label(section: dict) -> str:
    """The section and its state, or the elements left to approve when a person approved others of it."""
    if not is_partly_approved(section):
        return f"«{section['key']}» ({STATE_BY_STATUS[section['status']]})"
    names = [f"“{element['name']}” ({STATE_BY_STATUS[element['status']]})" for element in section["elements"]
             if element["status"] != "approved"]
    return f"«{section['key']}»: " + listed(names, MAX_NAMED_ELEMENTS, MAX_NAMES_LENGTH, "elements")


def listed(names: list[str], max_names: int, max_length: int, noun: str) -> str:
    """The first names, as many as the limits let in, and the number of the others."""
    n_of_shown = 1
    while n_of_shown < min(len(names), max_names) and len(", ".join(names[:n_of_shown + 1])) <= max_length:
        n_of_shown += 1
    n_of_others = len(names) - n_of_shown
    return ", ".join(names[:n_of_shown]) + (f" and {n_of_others} more {noun if n_of_others > 1 else noun[:-1]}" if n_of_others else "")


def approved_texts(section: dict) -> list[str]:
    """The approved text of a changed section or term, or of each changed element when a person approved others of it."""
    if is_partly_approved(section):
        approved_lines = section["compared"].split("\n")
        return [f"\n\nApproved text of “{element['name']}” in «{section['key']}»:\n"
                + "\n".join(approved_lines[element["before"]["first"] - 1:element["before"]["last"]])[:APPROVED_TEXT_LIMIT]
                for element in section["elements"] if element["status"] == "changed"]
    if section["status"] != "changed":
        return []
    return [f"\n\nApproved text of «{section['key']}»:\n{section['compared'][:APPROVED_TEXT_LIMIT]}"]


def after_read(store: approvals.Store, path: str, read_keys: set[str] | None = None) -> str | None:
    """The mark on the unreviewed sections of `path`, or on the ones among `read_keys` when a command printed only
    those."""
    all_sections = store.review_status(path)
    unreviewed = [section for section in all_sections
                  if section["status"] != "approved" and (read_keys is None or section["key"] in read_keys)]
    if not unreviewed:
        return None
    noun = "sections" if path != approvals.GLOSSARY else "terms"
    if len(unreviewed) > MAX_NAMED_SECTIONS and all(
            section["status"] == "new" and not is_partly_approved(section) for section in all_sections):
        return READ.format(path=path, listing=f"any of its {len(all_sections)} {noun}")
    mark = READ.format(path=path, listing=f"these {noun}: " + listed(
        [label(section) for section in unreviewed], len(unreviewed), MAX_LISTING_LENGTH, noun))
    texts_to_compare = [text for section in unreviewed for text in approved_texts(section)]
    n_of_shown = 0
    while n_of_shown < min(len(texts_to_compare), MAX_APPROVED_TEXTS) \
            and len(mark) + len(texts_to_compare[n_of_shown]) <= MAX_MARK_LENGTH:
        mark += texts_to_compare[n_of_shown]
        n_of_shown += 1
    n_of_others = len(texts_to_compare) - n_of_shown
    return mark + (f"\n\nThe approved texts of {n_of_others} more are in `{approvals.STORE}`." if n_of_others else "")


def openings(section_text: str) -> Iterator[str]:
    """The first characters of each line, which run on into the lines after a short one. Code blocks stay out: they
    repeat the project's own code."""
    line_start, fence = 0, None
    for line in section_text.split("\n"):
        fence_mark = approvals.FENCE.match(line)
        if fence_mark:
            fence = None if fence == fence_mark[1] else fence or fence_mark[1]
        elif line.strip() and not fence and len(section_text) >= N_OF_MATCHED_CHARACTERS:
            opening_start = min(line_start, len(section_text) - N_OF_MATCHED_CHARACTERS)
            yield section_text[opening_start:opening_start + N_OF_MATCHED_CHARACTERS]
        line_start += len(line) + 1


def printed_sections(root: Path, printed_text: str) -> dict[str, set[str]]:
    """The keys of the sections whose text a command printed, by file. A text that two files hold tells neither."""
    printed_text = approvals.normal(printed_text)
    if all(len(line) < N_OF_MATCHED_CHARACTERS for line in printed_text.split("\n")):
        return {}
    keys_by_opening_and_path = defaultdict(lambda: defaultdict(set))
    for path in [*approvals.context_files(root), approvals.GLOSSARY]:
        for key, section_text in approvals.text_by_key(root, path).items():
            for opening in openings(section_text):
                keys_by_opening_and_path[opening][path].add(key)
    printed_pieces = {printed_text[start:start + N_OF_MATCHED_CHARACTERS]
                      for start in range(len(printed_text) - N_OF_MATCHED_CHARACTERS + 1)}
    printed_keys_by_path = defaultdict(set)
    for opening in printed_pieces & keys_by_opening_and_path.keys():
        if len(keys_by_opening_and_path[opening]) == 1:
            for path, keys in keys_by_opening_and_path[opening].items():
                printed_keys_by_path[path] |= keys
    return printed_keys_by_path


def named_files(event: dict) -> list[str]:
    """The files the call names to read them."""
    tool_input = event.get("tool_input") or {}
    if event["tool_name"] == "Read":
        return [str(tool_input.get("file_path") or "")]
    command, cwd = str(tool_input.get("command") or ""), Path(event.get("cwd") or os.getcwd())
    # The main session stays in the folder a command entered, so the command may have started in one above it.
    paths_by_start = ([path for path in shell.read_paths(command, str(folder)) if os.path.isfile(path)]
                      for folder in (cwd, *cwd.parents))
    return next(filter(None, paths_by_start), [])


def command_output(event: dict) -> str:
    """The text a command printed, which a failed command leaves in `error`."""
    response = event.get("tool_response")
    return str((response.get("stdout") if isinstance(response, dict) else None) or event.get("error") or "")


def read_issues(tool_input: dict) -> list[str]:
    """The issues a `READ_ISSUE` call names: `get_issue` takes one `id`, `RetrieveEntities` a list of `entities` of
    several types, whose id may be an issue's URL."""
    entities = tool_input.get("entities")
    if entities is None:
        entities = [{"type": "Issue", "id": tool_input.get("id")}]
    if not isinstance(entities, list):
        return []
    issue_ids = [str(entity.get("id") or "") for entity in entities
                 if isinstance(entity, dict) and entity.get("type") == "Issue"]
    return list(dict.fromkeys(url[1] if (url := ISSUE_URL.search(issue_id)) else issue_id
                              for issue_id in issue_ids if issue_id))


def output(event: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False))


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict):
        return
    name = event.get("hook_event_name", "")
    if not event.get("session_id"):
        return
    root = approvals.git_root(Path(event.get("cwd") or os.getcwd()))
    if not (root / ".git").exists():
        return
    store = approvals.Store(root)
    tool_input = event.get("tool_input") or {}
    if name in {"SessionStart", "SubagentStart"}:
        mark = after_read(store, PRODUCT)
        if mark:
            output(name, mark)
    elif name in {"PostToolUse", "PostToolUseFailure"} and event.get("tool_name") in {"Read", "Bash"}:
        keys_by_path = printed_sections(root, command_output(event)) if event["tool_name"] == "Bash" else {}
        relative_paths = dict.fromkeys(approvals.relative(root, file_path) for file_path in named_files(event))
        marks = [after_read(store, path, None if path in relative_paths else keys_by_path[path])
                 for path in dict.fromkeys([*relative_paths, *sorted(keys_by_path)])
                 if path and (approvals.is_context(path) or path == approvals.GLOSSARY)]
        if any(marks):
            output(name, "\n\n".join(filter(None, marks)))
    elif name == "PostToolUse" and (read_issue := READ_ISSUE.match(str(event.get("tool_name")))):
        proposals = linear.proposals(read_issue["workspace"], read_issues(tool_input))
        marks = [ISSUE.format(issue=issue) for issue in proposals]
        if marks:
            output(name, "\n\n".join(marks))


if __name__ == "__main__":
    main()
