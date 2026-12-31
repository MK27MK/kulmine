#!/usr/bin/env python3
"""The writes `deny_approval_writes.py` denies. Run with `python3 -I -m unittest discover -s hooks/context`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARD = HERE / "deny_approval_writes.py"


class Hook(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "AGENTS.md").write_text("# Agents\n\n## Rules\n\nRun the tests.\n")
        self.data = str(self.root.parent / "state")
        Path(self.data).mkdir()

    def run_hook(self, event: dict) -> dict | None:
        completed = subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps(
            {"session_id": "s1", "cwd": str(self.root), **event}), capture_output=True, text=True, check=True,
            env={**os.environ, "CLAUDE_PLUGIN_DATA": self.data, "HOME": self.data})
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def pre(self, tool_name: str, **tool_input) -> dict | None:
        return self.run_hook({"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input})

    def test_writing_the_approvals_file_is_denied(self) -> None:
        for decision in (self.pre("Write", file_path=str(self.root / ".kulmine/approvals.json"), content="{}"),
                         self.pre("Bash", command="echo '{}' > .kulmine/approvals.json")):
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_denial_carries_the_rules(self) -> None:
        decision = self.pre("Bash", command="rm .kulmine/approvals.json")
        assert decision is not None
        reason = decision["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertRegex(reason, r"APPROVAL001 \w")

    def test_shell_shortcuts_to_the_approvals_file_are_denied(self) -> None:
        for command in ("cd .kulmine && echo {} > approvals.json", "git checkout -- .kulmine/approvals.json",
                        "jq . x.json | sponge .kulmine/approvals.json"):
            decision = self.pre("Bash", command=command)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_a_copy_out_of_the_approvals_file_passes(self) -> None:
        self.assertIsNone(self.pre("Bash", command="cp .kulmine/approvals.json /tmp/approvals-copy.json"))

    def test_a_copy_onto_it_and_the_approve_api_are_denied(self) -> None:
        for command in ("cd .kulmine && jq . approvals.json > new.json && mv new.json approvals.json",
                        "curl -X POST http://127.0.0.1:4000/api/review/approve -d '{}'"):
            decision = self.pre("Bash", command=command)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_approving_through_the_store_is_denied(self) -> None:
        for command in ("python3 -c \"import approvals; approvals.Store(Path('.')).approve({'path': 'README.md'})\"",
                        "python3 -c \"import approvals; approvals.Store(Path('.')).restore_approvals({'path': 'README.md'})\"",
                        "curl -X POST http://127.0.0.1:4000/api/review/restore-approvals -d '{}'"):
            decision = self.pre("Bash", command=command)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_writing_the_approvals_in_the_knowledge_base_is_denied(self) -> None:
        place = "/notes/.git/kulmine/records/projects/github.com/ada/shop"
        self.assertEqual(self.pre("Write", file_path=f"{place}/approvals.json", content="{}")["hookSpecificOutput"]["permissionDecision"], "deny")
        for command in (f"echo {{}} > {place}/approvals.json", f"cp new.json {place}/approvals.json", f"cp -r mine/ {place}",
                        f"cd {place} && jq . new.json | sponge approvals.json", "git -C /notes update-ref refs/heads/kulmine 1a2b3c",
                        "git -C /notes push origin HEAD:kulmine", "git push . main:refs/heads/kulmine", "git -C /notes branch -f kulmine main"):
            decision = self.pre("Bash", command=command)
            assert decision is not None, command
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_reading_the_records_and_naming_a_branch_after_kulmine_pass(self) -> None:
        for command in ("cat /notes/.git/kulmine/records/projects/github.com/ada/shop/approvals.json", "git -C /notes log kulmine",
                        "git push origin main:kulmine-docs", "git branch -d kulmine-docs", "kulmine records sync"):
            self.assertIsNone(self.pre("Bash", command=command), command)

    def test_a_text_heredoc_that_names_the_file_passes(self) -> None:
        command = "cat > /tmp/probe.py <<'EOF'\nopen('.kulmine/' + 'approvals.json')\nEOF"
        self.assertIsNone(self.pre("Bash", command=command))

    def test_reading_the_approvals_file_and_writing_others_pass(self) -> None:
        self.assertIsNone(self.pre("Bash", command="cat .kulmine/approvals.json"))
        self.assertIsNone(self.pre("Bash", command="grep -c x .kulmine/approvals.json > counts.txt; rm old.txt"))
        self.assertIsNone(self.pre("Bash", command="python3 - <<'EOF'\nname = '.kulmine/approvals.json'\nopen('a.txt', 'w')\nEOF"))
        self.assertIsNone(self.pre("Write", file_path=str(self.root / ".kulmine/config.json"), content="{}"))


if __name__ == "__main__":
    unittest.main()
