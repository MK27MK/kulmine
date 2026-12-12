#!/usr/bin/env python3
"""What `context.py` tells the agent about unreviewed context. Run with `python3 -I -m unittest discover -s hooks/context`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "context.py"


class Hook(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp()).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "AGENTS.md").write_text("# Agents\n\n## Rules\n\nRun the tests.\n")
        (self.root / "src").mkdir()
        self.data = tempfile.mkdtemp()

    def run_hook(self, event: dict) -> dict | None:
        completed = subprocess.run([sys.executable, "-I", str(SCRIPT)], input=json.dumps(
            {"session_id": "s1", "cwd": str(self.root), **event}), capture_output=True, text=True, check=True,
            env={**os.environ, "CLAUDE_PLUGIN_DATA": self.data, "HOME": self.data})
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def read(self, path: str) -> dict | None:
        return self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Read",
                              "tool_input": {"file_path": str(self.root / path)}})

    def edit(self, path: str) -> dict | None:
        return self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Edit",
                              "tool_input": {"file_path": str(self.root / path)}})

    def test_session_start_counts_unreviewed_sections(self) -> None:
        text = self.run_hook({"hook_event_name": "SessionStart", "source": "startup"})["hookSpecificOutput"]["additionalContext"]
        self.assertIn("2 of 2 sections", text)
        self.assertIn("`AGENTS.md` 2", text)

    def test_reading_unreviewed_context_marks_it(self) -> None:
        text = self.read("AGENTS.md")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("«Agents › Rules» (never approved)", text)

    def test_the_first_edit_in_the_repository_is_held_once(self) -> None:
        self.assertIsNone(self.edit(".kulmine/pages/plan/x.html"))
        self.assertIsNone(self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Write",
                                         "tool_input": {"file_path": str(Path(self.data) / "notes.md")}}))
        held = self.edit("src/app.py")["hookSpecificOutput"]
        self.assertEqual(held["permissionDecision"], "deny")
        self.assertIn("pre-task verification", held["permissionDecisionReason"])
        self.assertIn("The code the task changes or calls", held["permissionDecisionReason"])
        self.assertNotIn("No person has approved", held["permissionDecisionReason"])
        self.assertIsNone(self.edit("src/app.py"))

    def test_the_verification_lists_the_unreviewed_context_read(self) -> None:
        self.read("AGENTS.md")
        reason = self.edit("src/app.py")["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("No person has approved", reason)
        self.assertIn("«Agents › Rules» (never approved)", reason)

    def test_approved_context_is_not_marked(self) -> None:
        sys.path.insert(0, str(HERE.parents[1] / "skills" / "context-review" / "scripts"))
        import approvals
        store = approvals.Store(self.root)
        store.approve_file({"path": "AGENTS.md", "sections": {s["key"]: s["text"] for s in store.file_status("AGENTS.md")}})
        self.assertIsNone(self.read("AGENTS.md"))
        self.assertIn("every section", self.run_hook({"hook_event_name": "SessionStart"})["hookSpecificOutput"]["additionalContext"])

    def test_an_issue_is_marked_only_when_linear_says_the_agent_wrote_it(self) -> None:
        # Without credentials for the workspace, linear.proposal answers None: nothing is said.
        self.assertIsNone(self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "mcp__linear-acme__get_issue",
                                         "tool_input": {"id": "ENG-1"}}))

    def test_files_outside_the_context_are_ignored(self) -> None:
        (self.root / "src" / "app.py").write_text("print(1)\n")
        self.assertIsNone(self.read("src/app.py"))


if __name__ == "__main__":
    unittest.main()
