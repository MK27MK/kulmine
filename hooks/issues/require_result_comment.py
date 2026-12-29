#!/usr/bin/env python3
"""Ask for the comment with the result before a call declares an issue's work ready.

`PreToolUse`, on the two calls that declare an issue's work ready:

- a Linear `UpdateIssue`, or `save_issue` on a server with the older tools, that moves the issue to a review or a
  completed state;
- a Bash `gh pr create` that opens a pull request ready for review, for each issue of the project's team it closes
  (`Fixes ENG-12`), since Linear's GitHub integration then moves the issue.

The hook denies the call while an issue in progress lacks a comment from the agent since its work started. It asks Linear
(`skills/config/scripts/linear.py`), so a comment of an earlier session counts. The call passes when Linear
fails to answer or this computer lacks a credential for the workspace. `BulkUpdateIssue` passes, since it tidies up
issues. `skills/config/issues.md` describes the contents of the comment.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS.parent / "skills" / "config" / "scripts"))
import shell  # noqa: E402
from settings import project  # noqa: E402

MOVE_ISSUE = re.compile(r"^mcp__linear-(?P<workspace>[\w-]+)__(save_issue|UpdateIssue)$")
CLOSED_ISSUE = re.compile(r"\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s+([A-Z][A-Z0-9]*)-(\d+)\b", re.I)
REASON = ("kulmine: ISSUE001 {issues} lacks a comment from you since its work started. Post the comment with the result first "
          "(\"Comments\" in the `issues.md` of `kulmine:config`), then repeat this call.")


def opens_pull_request(command: str) -> bool:
    """Whether the command opens a pull request that is ready for review."""
    return any(words[:3] == ["gh", "pr", "create"] and not {"--draft", "-d"} & set(words)
               for words in shell.invocations(command))


def moved_issue(workspace: str, tool_input: dict) -> list[str | None]:
    import linear  # Loading its network modules takes time, and this hook runs before every shell command.
    issue, issue_state = tool_input.get("issue"), tool_input.get("state")
    issue_id = issue.get("id") if isinstance(issue, dict) else tool_input.get("id")
    if not issue_id or not issue_state:
        return []
    return [linear.finished_without_comment(workspace, str(issue_id), issue_state)]


def closed_issues(command: str, cwd: Path) -> list[str | None]:
    issue_keys = {(team.upper(), int(number)) for team, number in CLOSED_ISSUE.findall(command)}
    if not issue_keys or not opens_pull_request(command):
        return []
    import linear  # As in `moved_issue`.
    import pages
    tracker = pages.config(project(cwd))["tracker"]
    if not tracker or not tracker.get("workspace"):
        return []
    return [linear.finished_without_comment(tracker["workspace"], f"{team}-{number}")
            for team, number in sorted(issue_keys) if team == tracker["team"].upper()]


def main() -> None:
    try:
        event = json.load(sys.stdin)
        tool_input = event.get("tool_input") or {}
        move = MOVE_ISSUE.match(str(event.get("tool_name")))
        issues = (moved_issue(move["workspace"], tool_input) if move
                  else closed_issues(str(tool_input.get("command") or ""), Path(event.get("cwd") or os.getcwd())))
    except (OSError, ValueError, AttributeError):
        return
    uncommented_issues = [issue for issue in issues if issue]
    if uncommented_issues:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": REASON.format(issues=", ".join(uncommented_issues))}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
