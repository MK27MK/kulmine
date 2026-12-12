#!/usr/bin/env python3
"""Tell the agent which context no person has approved, and hold its first edit for the pre-task verification.

Context and its review status come from `skills/context-review/scripts/approvals.py`: the sections of the project's
markdown files and the terms of its glossary, each approved by a person on the review page or not. The rule that
unreviewed context is a proposal lives in `rules/context.md`; this hook supplies the data, chosen by
`hook_event_name`:

- `SessionStart`: how many sections are unreviewed, in which files.
- `PostToolUse` on `Read`: the unreviewed sections of the file just read, with the approved text of the changed ones,
  and a note in the session state that the agent has read them.
- `PostToolUse` on a Linear `get_issue`: when the agent acts in Linear as its own user (`kulmine linear --agent`),
  whether that user wrote the issue with no person's edit since (`skills/tracking/scripts/linear.py`).
- `PreToolUse` on `Edit|Write|MultiEdit|NotebookEdit`: once per session, the first edit in the repository is denied
  with the pre-task verification: check everything that already exists for the task (the code it changes or calls,
  that code's tests, the context about it) and fix what the task builds on before starting it. The unreviewed
  context the session has read is listed. Edits outside the repository and under `.kulmine/` (page working copies)
  are not held.

Context read through Bash or Grep is not seen. State lives in `$CLAUDE_PLUGIN_DATA/context/`, one file per session.
Silent with `KULMINE_CONTEXT=off`.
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

N_OF_FILES_LISTED = 8
APPROVED_TEXT_LIMIT = 600
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GET_ISSUE = re.compile(r"^mcp__linear-(?P<workspace>[\w-]+)__get_issue$")

SUMMARY = (
    "kulmine context review: {n_of_unreviewed} of {n_of_sections} sections of this project's context have text no "
    "person approved: {files}. The user approves them on the review page (`kulmine review`)."
)
ALL_APPROVED = "kulmine context review: a person approved the current text of every section of this project's context."
READ = "kulmine context review: in `{path}`, a person has not approved the current text of {listing}.{approved}"
ISSUE = ("kulmine context review: your own Linear user wrote {issue} and no person has edited its description "
         "since, so no person has approved it.")
VERIFY = (
    "kulmine pre-task verification: before your first edit, verify what already exists for this task, so the task "
    "doesn't build on wrong code or wrong claims:\n"
    "- The code the task changes or calls: check that it does what its names, docstrings and callers say, and look "
    "for bugs, misleading names, duplication and dead code. Don't copy its conventions where they are wrong.\n"
    "- The tests of that code: run them, and check they test the behavior the code claims; a missing or wrong test is "
    "a finding.\n"
    "- The context about the task (docs, decisions, the issue, glossary terms): check each claim against the code and "
    "the primary sources it describes.{unreviewed}\n\n"
    "Fix the findings the task builds on first, kept apart from the task's own change: fixed context stays "
    "unreviewed until the user approves it. Open an issue in the project's tracker for each finding outside the "
    "task, or list them for the user when there is no tracker. Report every finding to the user, and every "
    "contradiction with approved context. Then retry this edit: this check runs once per session."
)
UNREVIEWED = " No person has approved this context you read:\n{listing}"


def state_path(session: str) -> Path:
    data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data / "context" / (re.sub(r"[^\w-]", "_", session) + ".json")


def load(session: str) -> dict:
    try:
        return json.loads(state_path(session).read_text())
    except (OSError, ValueError):
        return {}


def save(session: str, state: dict) -> None:
    path = state_path(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state))


def label(section: dict) -> str:
    kind = "changed since its approval" if section["status"] == "changed" else "never approved"
    return f"«{section['key']}» ({kind})"


def summary(store: approvals.Store) -> str | None:
    files = store.summary()
    if not files:
        return None
    pending = sorted((f for f in files if f["new"] + f["changed"]), key=lambda f: -(f["new"] + f["changed"]))
    if not pending:
        return ALL_APPROVED
    listed = ", ".join(f"`{f['path']}` {f['new'] + f['changed']}" for f in pending[:N_OF_FILES_LISTED])
    if len(pending) > N_OF_FILES_LISTED:
        listed += f" and {len(pending) - N_OF_FILES_LISTED} more files"
    return SUMMARY.format(n_of_unreviewed=sum(f["new"] + f["changed"] for f in pending),
                          n_of_sections=sum(f["new"] + f["changed"] + f["approved"] for f in files), files=listed)


def after_read(store: approvals.Store, path: str, state: dict) -> str | None:
    unreviewed = store.unreviewed(path)
    if not unreviewed:
        return None
    state.setdefault("read", {})[path] = [label(s) for s in unreviewed]
    approved = "".join(f"\n\nApproved text of «{s['key']}»:\n{s['approved'][:APPROVED_TEXT_LIMIT]}"
                       for s in unreviewed if s["status"] == "changed" and s.get("approved"))
    noun = "these sections" if path != approvals.GLOSSARY else "these terms"
    return READ.format(path=path, listing=f"{noun}: " + ", ".join(label(s) for s in unreviewed), approved=approved)


def before_edit(root: Path, file_path: str, state: dict) -> str | None:
    if state.get("verified"):
        return None
    target = approvals.relative(root, file_path) if file_path else None
    if target is None or target.split("/", 1)[0] == ".kulmine":
        return None
    state["verified"] = True
    read = state.get("read") or {}
    listing = "\n".join(f"  - `{path}`: {', '.join(labels)}" for path, labels in read.items())
    return VERIFY.format(unreviewed=UNREVIEWED.format(listing=listing) if read else "")


def output(event: str, key: str, text: str) -> None:
    if event == "PreToolUse":
        payload = {"hookEventName": event, "permissionDecision": "deny", "permissionDecisionReason": text}
    else:
        payload = {"hookEventName": event, key: text}
    print(json.dumps({"hookSpecificOutput": payload}, ensure_ascii=False))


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
    session = event["session_id"]
    tool_input = event.get("tool_input") or {}
    if name == "SessionStart":
        text = summary(store)
        if text:
            output(name, "additionalContext", text)
    elif name == "PostToolUse" and event.get("tool_name") == "Read":
        path = approvals.relative(root, str(tool_input.get("file_path") or ""))
        if path and (approvals.is_context(path) or path == approvals.GLOSSARY):
            state = load(session)
            text = after_read(store, path, state)
            if text:
                save(session, state)
                output(name, "additionalContext", text)
    elif name == "PostToolUse" and GET_ISSUE.match(str(event.get("tool_name"))):
        issue = str(tool_input.get("id") or "")
        if issue and linear.proposal(GET_ISSUE.match(event["tool_name"])["workspace"], issue):
            state = load(session)
            state.setdefault("read", {})[f"Linear {issue}"] = ["the description (written by your Linear user)"]
            save(session, state)
            output(name, "additionalContext", ISSUE.format(issue=issue))
    elif name == "PreToolUse" and event.get("tool_name") in EDIT_TOOLS:
        state = load(session)
        text = before_edit(root, str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""), state)
        if text:
            save(session, state)
            output(name, "permissionDecisionReason", text)


if __name__ == "__main__":
    main()
