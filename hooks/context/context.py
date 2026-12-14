#!/usr/bin/env python3
"""Tell the agent which context no person has approved, when it reads it.

Context and its review status come from `skills/context-review/scripts/approvals.py`: the sections of the project's
markdown files and the terms of its glossary, each approved by a person on the review page or not. The rule that
unreviewed context is a proposal lives in `rules/context.md`; this hook supplies the data, chosen by
`hook_event_name`:

- `PostToolUse` on `Read`: the unreviewed sections of the file just read, with the approved text of the changed ones.
- `PostToolUse` on a Linear `get_issue`: when the agent acts in Linear as its own user (`kulmine linear --agent`),
  whether that user wrote the issue with no person's edit since (`skills/tracking/scripts/linear.py`).

Context read through Bash or Grep is not seen. Silent with `KULMINE_CONTEXT=off`.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "context-review" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "tracking" / "scripts"))
import approvals  # noqa: E402
import linear  # noqa: E402

APPROVED_TEXT_LIMIT = 600
GET_ISSUE = re.compile(r"^mcp__linear-(?P<workspace>[\w-]+)__get_issue$")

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


def output(event: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False))


def main() -> None:
    if os.environ.get("KULMINE_CONTEXT") == "off":
        return
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or not event.get("session_id"):
        return
    name = event.get("hook_event_name", "")
    root = approvals.git_root(Path(event.get("cwd") or os.getcwd()))
    if not (root / ".git").exists():
        return
    store = approvals.Store(root)
    tool_input = event.get("tool_input") or {}
    if name == "PostToolUse" and event.get("tool_name") == "Read":
        path = approvals.relative(root, str(tool_input.get("file_path") or ""))
        if path and (approvals.is_context(path) or path == approvals.GLOSSARY):
            text = after_read(store, path)
            if text:
                output(name, text)
    elif name == "PostToolUse" and GET_ISSUE.match(str(event.get("tool_name"))):
        issue = str(tool_input.get("id") or "")
        if issue and linear.proposal(GET_ISSUE.match(event["tool_name"])["workspace"], issue):
            output(name, ISSUE.format(issue=issue))


if __name__ == "__main__":
    main()
