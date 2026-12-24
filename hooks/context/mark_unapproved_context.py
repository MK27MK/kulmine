#!/usr/bin/env python3
"""Tell the agent which context no person has approved, when it reads it.

Context and its review status come from `skills/context-review/scripts/approvals.py`: the sections of the project's
markdown files and the terms of its glossary, each approved by a person on the review page or not. The guide that
unreviewed context is a proposal lives in `rules/context.md`; this hook supplies the data, and
`deny_approval_writes.py` keeps the agent from approving. `PostToolUse`:

- on `Read`, and on `Bash` for each file a command prints (`cat`, `head`, `sed -n`, as `hooks/shell.py` reads
  them): the unreviewed sections of the file just read, with the approved text of the changed ones. A command that prints a
  file and then fails arrives as `PostToolUseFailure`.
- on a Linear `RetrieveEntities`, or `get_issue` on a server with the older tools: when the agent acts in Linear as its
  own user (`kulmine linear --agent`), which of the issues read that user wrote with no person's edit since
  (`skills/issue-tracking/scripts/linear.py`).

Context read through Grep is not seen.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "context-review" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "issue-tracking" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import approvals  # noqa: E402
import linear  # noqa: E402
import shell  # noqa: E402

APPROVED_TEXT_LIMIT = 600
READ_ISSUE = re.compile(r"^mcp__linear-(?P<workspace>[\w-]+)__(get_issue|RetrieveEntities)$")
ISSUE_URL = re.compile(r"/issue/([A-Za-z0-9]+-\d+)")

READ = "kulmine context review: in `{path}`, a person has not approved the current text of {listing}.{approved}"
ISSUE = ("kulmine context review: your own Linear user wrote {issue} and no person has edited its description "
         "since, so no person has approved it.")


def label(section: dict) -> str:
    kind = "changed since its approval" if section["status"] == "changed" else "never approved"
    return f"«{section['key']}» ({kind})"


def after_read(store: approvals.Store, path: str) -> str | None:
    unreviewed = store.unreviewed(path)
    if not unreviewed:
        return None
    approved = "".join(f"\n\nApproved text of «{s['key']}»:\n{s['approved'][:APPROVED_TEXT_LIMIT]}"
                       for s in unreviewed if s["status"] == "changed" and s.get("approved"))
    noun = "these sections" if path != approvals.GLOSSARY else "these terms"
    return READ.format(path=path, listing=f"{noun}: " + ", ".join(label(s) for s in unreviewed), approved=approved)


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
    if name in {"PostToolUse", "PostToolUseFailure"} and event.get("tool_name") in {"Read", "Bash"}:
        if event["tool_name"] == "Read":
            file_paths = [str(tool_input.get("file_path") or "")]
        else:
            command, cwd = str(tool_input.get("command") or ""), Path(event.get("cwd") or os.getcwd())
            # The main session stays in the folder a command entered, so the command may have started in one above it.
            paths_by_start = ([path for path in shell.read_paths(command, str(folder)) if os.path.isfile(path)]
                              for folder in (cwd, *cwd.parents))
            file_paths = next(filter(None, paths_by_start), [])
        relative_paths = dict.fromkeys(approvals.relative(root, file_path) for file_path in file_paths)
        marks = [after_read(store, path) for path in relative_paths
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
