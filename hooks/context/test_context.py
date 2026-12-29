#!/usr/bin/env python3
"""What `mark_unapproved_context.py` tells the agent about unreviewed context, and the writes
`deny_approval_writes.py` denies. Run with `python3 -I -m unittest discover -s hooks/context`."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mark_unapproved_context  # noqa: E402

SCRIPT = HERE / "mark_unapproved_context.py"
GUARD = HERE / "deny_approval_writes.py"


class Hook(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "AGENTS.md").write_text("# Agents\n\n## Rules\n\nRun the tests.\n")
        (self.root / "src").mkdir()
        self.data = str(self.root.parent / "state")
        Path(self.data).mkdir()

    def run_hook(self, event: dict, script: Path = SCRIPT) -> dict | None:
        completed = subprocess.run([sys.executable, "-I", str(script)], input=json.dumps(
            {"session_id": "s1", "cwd": str(self.root), **event}), capture_output=True, text=True, check=True,
            env={**os.environ, "CLAUDE_PLUGIN_DATA": self.data, "HOME": self.data})
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def read(self, path: str) -> dict | None:
        return self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Read",
                              "tool_input": {"file_path": str(self.root / path)}})

    def test_reading_unreviewed_context_marks_it(self) -> None:
        text = self.read("AGENTS.md")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("«Agents › Rules» (never approved)", text)

    def test_a_session_starts_with_the_marks_on_the_product_file_it_imports(self) -> None:
        for event in ("SessionStart", "SubagentStart"):
            self.assertIsNone(self.run_hook({"hook_event_name": event}))
        (self.root / "PRODUCT.md").write_text("# Product\n\n## Scale\n\nBuild for one shop.\n")
        for event in ("SessionStart", "SubagentStart"):
            hook_output = self.run_hook({"hook_event_name": event})["hookSpecificOutput"]
            self.assertEqual(hook_output["hookEventName"], event)
            self.assertIn("«Product › Scale» (never approved)", hook_output["additionalContext"])

    def test_reading_unreviewed_context_with_the_shell_marks_it(self) -> None:
        bash = self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Bash",
                              "tool_input": {"command": "sed -n 1,40p AGENTS.md | head"}})
        self.assertIn("«Agents › Rules» (never approved)", bash["hookSpecificOutput"]["additionalContext"])

    def test_a_command_that_prints_context_and_then_fails_marks_it(self) -> None:
        hook_output = self.run_hook({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "error": "Exit code 1",
                                     "tool_input": {"command": "cat AGENTS.md; grep cart src/app.py"}})["hookSpecificOutput"]
        self.assertIn("«Agents › Rules» (never approved)", hook_output["additionalContext"])
        self.assertEqual(hook_output["hookEventName"], "PostToolUseFailure")

    def test_the_shell_reads_context_from_any_folder(self) -> None:
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "cache.md").write_text("# Cache\n\nIt expires after an hour.\n")
        for command, cwd in (("cd docs && cat cache.md", self.root), ("cat docs/*.md", self.root),
                             ('DOCS=docs; head -n 5 "$DOCS/cache.md"', self.root),
                             # The main session stays in the folder a command entered.
                             ("cd docs && cat cache.md", docs), ("cat docs/cache.md; cd docs", docs)):
            with self.subTest(command=command, cwd=cwd.name):
                bash = self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(cwd),
                                      "tool_input": {"command": command}})
                self.assertIn("in `docs/cache.md`", str(bash))

    def printed(self, command: str, **event_fields) -> str:
        """The hook's words on a command that the shell runs in the project."""
        completed = subprocess.run(["bash", "-c", command], cwd=self.root, capture_output=True, text=True)
        return str(self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Bash",
                                  "tool_input": {"command": command}, "tool_response": {"stdout": completed.stdout},
                                  **event_fields}) or "")

    def write_docs(self) -> None:
        for file, text in {
                "docs/shipping.md": "# Shipping\n\n## Threshold\n\nShipping is free for every cart of 50 euros or more.\n\n"
                                    "## Countries\n\nThe shop sends its parcels to Italy, France and Germany.\n",
                "docs/totals.md": "# Totals\n\nRead the page on the cart before you change a price.\n\n"
                                  "```python\ntotal = sum(price * count for price, count in cart.items())\n```\n",
                "docs/coupons.md": "# Coupons\n\nRead the page on the cart before you change a price.\n",
                "src/cart.py": "total = sum(price * count for price, count in cart.items())\n"}.items():
            (self.root / file).parent.mkdir(exist_ok=True)
            (self.root / file).write_text(text)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)

    def test_context_is_marked_however_the_command_prints_it(self) -> None:
        self.write_docs()
        for command in ("cat $(git ls-files)", "git ls-files | xargs cat", "find docs -name '*.md' -exec cat {} +",
                        "for file in $(git ls-files); do cat $file; done", "git show :docs/shipping.md",
                        "awk 1 docs/shipping.md", "grep -rn '' docs"):
            with self.subTest(command=command):
                self.assertIn("«Shipping › Threshold»", self.printed(command))
        failed = {"hook_event_name": "PostToolUseFailure", "tool_response": None,
                  "error": "Exit code 1\nShipping is free for every cart of 50 euros or more."}
        self.assertIn("«Shipping › Threshold»", self.printed("git ls-files | xargs cat; false", **failed))

    def test_a_search_marks_only_the_sections_it_printed(self) -> None:
        self.write_docs()
        mark = self.printed("grep -rn parcels docs")
        self.assertIn("«Shipping › Countries»", mark)
        self.assertNotIn("Threshold", mark)

    def test_a_printed_glossary_marks_its_terms(self) -> None:
        self.write_docs()
        (self.root / "GLOSSARY.md").write_text(
            "# Glossary\n\n**Cart**:\nThe articles a customer has chosen and not paid for yet.\n\n"
            "**Parcel**:\nThe box with the articles of one paid order.\n")
        mark = self.printed("grep -rn 'not paid' .")
        self.assertIn("in `GLOSSARY.md`, a person has not approved the current text of these terms: «Cart»", mark)
        self.assertNotIn("Parcel", mark)

    def test_text_that_more_files_hold_marks_no_document(self) -> None:
        self.write_docs()
        for command in ("awk 1 src/cart.py", "echo Read the page on the cart before you change a price."):
            with self.subTest(command=command):
                self.assertEqual(self.printed(command), "")

    def test_a_long_document_with_no_approved_section_is_marked_in_a_few_words(self) -> None:
        (self.root / "docs").mkdir()
        (self.root / "docs" / "faq.md").write_text("\n".join(f"## Question {number}\n\nYes.\n" for number in range(30)))
        mark = self.read("docs/faq.md")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("any of its 30 sections", mark)
        self.assertLess(len(mark), 200)

    def approve(self, path: str) -> None:
        store = mark_unapproved_context.approvals.Store(self.root)
        store.approve({"path": path, "sections": {section["key"]: {"text": section["text"], "elements": None}
                                                  for section in store.file_status(path)}})

    def test_a_mark_on_many_changed_sections_stays_whole(self) -> None:
        sections = [f"## Question {number}\n\n" + "Yes, for every order. " * 100 for number in range(30)]
        (self.root / "PRODUCT.md").write_text("\n\n".join(sections))
        self.approve("PRODUCT.md")
        (self.root / "PRODUCT.md").write_text("\n\n".join(section.replace("Yes", "No") for section in sections))
        mark = self.run_hook({"hook_event_name": "SessionStart"})["hookSpecificOutput"]["additionalContext"]
        self.assertIn("«Question 29» (changed since its approval)", mark)
        self.assertIn("Approved text of «Question 0»:\n## Question 0\n\nYes", mark)
        self.assertLessEqual(len(mark), 10_000)

    def test_approved_context_is_not_marked(self) -> None:
        self.approve("AGENTS.md")
        self.assertIsNone(self.read("AGENTS.md"))

    def read_from_linear(self, tool_name: str, tool_input: dict, agent_issues: set[str]) -> str:
        """The hook's words on a read from the workspace `acme`, where the agent wrote `agent_issues`."""
        event = {"session_id": "s1", "cwd": str(self.root), "hook_event_name": "PostToolUse",
                 "tool_name": f"mcp__linear-acme__{tool_name}", "tool_input": tool_input}
        with mock.patch.object(mark_unapproved_context.linear, "proposals", side_effect=lambda workspace, issue_ids: [
                issue_id for issue_id in issue_ids if workspace == "acme" and issue_id in agent_issues]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            mark_unapproved_context.main()
        return json.loads(stdout.getvalue())["hookSpecificOutput"]["additionalContext"] if stdout.getvalue() else ""

    def test_the_issues_the_agent_wrote_are_marked_among_the_entities_read(self) -> None:
        text = self.read_from_linear("RetrieveEntities", {"entities": [
            {"type": "Project", "id": "ENG-9"}, {"type": "Issue", "id": "ENG-1"}, {"type": "Issue", "id": "ENG-2"},
            {"type": "Issue", "id": "https://linear.app/acme/issue/ENG-3/some-title"}]}, {"ENG-1", "ENG-3", "ENG-9"})
        self.assertEqual(re.findall(r"wrote (\S+)", text), ["ENG-1", "ENG-3"])

    def test_an_issue_read_with_the_older_tool_is_marked(self) -> None:
        self.assertIn("wrote ENG-1", self.read_from_linear("get_issue", {"id": "ENG-1"}, {"ENG-1"}))

    def test_an_issue_is_not_marked_without_credentials_for_the_agent(self) -> None:
        self.assertIsNone(self.run_hook({"hook_event_name": "PostToolUse",
                                         "tool_name": "mcp__linear-acme__RetrieveEntities",
                                         "tool_input": {"entities": [{"type": "Issue", "id": "ENG-1"}]}}))

    def test_the_hook_runs_on_both_read_tools(self) -> None:
        groups = json.loads((HERE.parent / "hooks.json").read_text())["hooks"]["PostToolUse"]
        matchers = [group["matcher"] for group in groups if "mark_unapproved_context" in json.dumps(group["hooks"])]
        for tool_name in ("RetrieveEntities", "get_issue"):
            self.assertTrue(any(re.search(matcher, f"mcp__linear-acme__{tool_name}") for matcher in matchers), tool_name)

    def test_files_outside_the_context_are_ignored(self) -> None:
        (self.root / "src" / "app.py").write_text("print(1)\n")
        self.assertIsNone(self.read("src/app.py"))

    def pre(self, tool_name: str, **tool_input) -> dict | None:
        return self.run_hook({"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}, GUARD)

    def test_writing_the_approvals_file_is_denied(self) -> None:
        for decision in (self.pre("Write", file_path=str(self.root / ".kulmine/approvals.json"), content="{}"),
                         self.pre("Bash", command="echo '{}' > .kulmine/approvals.json")):
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_denial_carries_the_rules(self) -> None:
        decision = self.pre("Bash", command="rm .kulmine/approvals.json")
        assert decision is not None
        reason = decision["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("APPROVAL001", reason)
        self.assertIn("APPROVAL002", reason)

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

    def test_a_partly_approved_section_names_the_elements_left(self) -> None:
        guide = self.root / "docs" / "shipping.md"
        guide.parent.mkdir()
        guide.write_text("# Shipping\n\n## Costs\n\nFree above 50 euros.\n\n- Standard takes five days.\n- Pickup is free.\n")
        self.approve("docs/shipping.md")
        guide.write_text("# Shipping\n\n## Costs\n\nFree above 60 euros.\n\n- Standard takes five days.\n- Express takes one day.\n")
        shipping_mark = self.read("docs/shipping.md")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("these sections: «Shipping › Costs»: “Free above 60 euros.” (changed since its approval), "
                      "“Pickup is free.” (approved, then deleted), “Express takes one day.” (never approved).", shipping_mark)
        self.assertTrue(shipping_mark.endswith("Approved text of “Free above 60 euros.” in «Shipping › Costs»:\nFree above 50 euros."),
                        shipping_mark)

    def test_a_mark_on_many_elements_stays_whole_and_counts_the_others(self) -> None:
        paragraphs = [f"Question {number} has " + f"answer{number} " * 80 for number in range(40)]
        (self.root / "PRODUCT.md").write_text("# Product\n\nA shop.\n\n" + "\n\n".join(paragraphs))
        self.approve("PRODUCT.md")
        (self.root / "PRODUCT.md").write_text("# Product\n\nA shop.\n\n" + "\n\n".join(
            paragraph.replace("Question", "Reply") for paragraph in paragraphs))
        product_mark = self.run_hook({"hook_event_name": "SessionStart"})["hookSpecificOutput"]["additionalContext"]
        self.assertRegex(product_mark, r"and \d+ more elements\.")
        self.assertIn("The approved texts of 30 more are in `.kulmine/approvals.json`.", product_mark)
        self.assertLessEqual(len(product_mark), 10_000)

    def test_a_heading_with_only_subsections_is_no_section_to_review(self) -> None:
        self.assertNotIn("«Agents»", self.read("AGENTS.md")["hookSpecificOutput"]["additionalContext"])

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
