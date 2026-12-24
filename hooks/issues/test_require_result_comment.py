"""The hook that asks for the result comment: the calls it holds and the calls it lets pass. Run with
`python3 -I -m unittest discover -s hooks/issues`."""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import require_result_comment as hook  # noqa: E402
import linear  # noqa: E402

MOVE = "mcp__linear-acme__UpdateIssue"


class RequireResultComment(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / ".kulmine").mkdir()
        (self.root / ".kulmine" / "config.json").write_text(json.dumps(
            {"tracker": {"kind": "linear", "team": "ENG", "workspace": "acme"}}))

    def reason(self, tool_name: str, tool_input: dict, is_commented: bool = False) -> str | None:
        """The hook's reason for denying the call, or None when it passes. `self.asked` holds its questions to Linear."""
        event = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.root)}
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                mock.patch.object(sys, "stdout", io.StringIO()) as output, \
                mock.patch.object(linear, "finished_without_comment",
                                  side_effect=lambda _, issue, *state: None if is_commented else issue) as question:
            hook.main()
        self.asked = [call.args for call in question.call_args_list]
        if not output.getvalue():
            return None
        hook_output = json.loads(output.getvalue())["hookSpecificOutput"]
        self.assertEqual(hook_output["permissionDecision"], "deny")
        return hook_output["permissionDecisionReason"]

    def test_a_move_without_a_comment_is_denied(self) -> None:
        self.assertIn("ENG-1", self.reason(MOVE, {"issue": {"id": "ENG-1"}, "state": {"name": "Done"}}))
        self.assertEqual(self.asked, [("acme", "ENG-1", {"name": "Done"})])
        self.assertIn("ENG-1", self.reason("mcp__linear-acme__save_issue", {"id": "ENG-1", "state": "Done"}))
        self.assertIsNone(self.reason(MOVE, {"issue": {"id": "ENG-1"}, "state": {"name": "Done"}}, is_commented=True))

    def test_an_update_that_keeps_the_state_asks_linear_nothing(self) -> None:
        self.assertIsNone(self.reason(MOVE, {"issue": {"id": "ENG-1"}, "title": "Cart: pay by card"}))
        self.assertEqual(self.asked, [])

    def test_a_pull_request_that_closes_an_uncommented_issue_is_denied(self) -> None:
        command = 'cd app && gh pr create --title "Cart: pay by card" --body "$(cat <<\'EOF\'\nFixes ENG-1\nEOF\n)"'
        self.assertIn("ENG-1", self.reason("Bash", {"command": command}))
        self.assertEqual(self.asked, [("acme", "ENG-1")])

    def test_other_commands_pass(self) -> None:
        for command in ("gh pr create --draft --body 'Fixes ENG-1'", "gh pr create --body 'Fixes OPS-1'",
                        "gh pr create --body 'See ENG-1'", "git commit -m 'Fixes ENG-1'", "gh pr view"):
            with self.subTest(command):
                self.assertIsNone(self.reason("Bash", {"command": command}))
                self.assertEqual(self.asked, [])

    def test_the_registered_matchers_reach_the_calls(self) -> None:
        groups = json.loads((HERE.parent / "hooks.json").read_text())["hooks"]["PreToolUse"]
        matchers = [group["matcher"] for group in groups if "require_result_comment" in str(group["hooks"])]
        for tool_name in ("Bash", MOVE, "mcp__linear-acme__save_issue"):
            self.assertTrue(any(re.search(matcher, tool_name) for matcher in matchers), tool_name)
        self.assertFalse(any(re.search(matcher, "mcp__linear-acme__BulkUpdateIssue") for matcher in matchers))


if __name__ == "__main__":
    unittest.main()
