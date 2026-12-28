#!/usr/bin/env python3
"""Harness files: which paths instruct an agent, the guide on a session's first edit of one, the model check that reads
each edit of one, and the commands of the review. Run with `python3 -I -m unittest discover -s hooks/instructions`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "judge"))
import harness_files  # noqa: E402

SCRIPT = HERE / "harness_files.py"
HOOK = HERE / "show_harness_rules.py"


class HarnessPaths(unittest.TestCase):
    def test_the_files_that_instruct_an_agent_are_harness_files(self):
        for path in ("CLAUDE.md", "docs/CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", "skills/checkout/SKILL.md",
                     "skills/checkout/payments.md", ".claude/skills/deploy/SKILL.md", ".claude/rules/tests.md",
                     "rules/behavior.md", "rules/payments/refunds.md", ".claude/rules/api/errors.md",
                     "agents/reviewer.md", ".claude/agents/reviewer.md", "output-styles/terse.md",
                     ".claude/commands/ship.md", "hooks/chat/rules.md", "clients/till/.claude/rules/tests.md"):
            self.assertTrue(harness_files.is_harness_path(path), path)

    def test_each_harness_file_has_the_mechanism_that_brings_it_to_the_agent(self):
        for path, mechanism in {"docs/CLAUDE.md": "instructions", "skills/checkout/payments.md": "skill", ".claude/rules/api/errors.md": "rule",
                                "clients/till/.claude/skills/verify/SKILL.md": "skill", "agents/reviewer.md": "subagent",
                                ".claude/commands/ship.md": "command", "output-styles/terse.md": "output style",
                                "hooks/chat/rules.md": "hook rules", "README.md": None}.items():
            self.assertEqual(harness_files.mechanism(path), mechanism, path)

    def test_docs_and_code_are_not_harness_files(self):
        for path in ("README.md", "PRODUCT.md", "DESIGN.md", "SECURITY.md", "docs/rules/pricing.md", "skills/checkout/README.md", "skills/checkout/scripts/run.py",
                     "hooks/chat/notes.md", "src/agents/reviewer.md", "rules/behavior.txt", "CHANGELOG.md"):
            self.assertFalse(harness_files.is_harness_path(path), path)


class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "skills" / "checkout").mkdir(parents=True)
        (self.root / "skills" / "checkout" / "SKILL.md").write_text("# Checkout\n")
        (self.root / "README.md").write_text("# Shop\n")
        (self.root / "CLAUDE.md").write_text("- Run the tests.\n")
        self.env = {**os.environ, "CLAUDE_PLUGIN_DATA": str(Path(self.tmp.name) / "plugin")}

    def tearDown(self):
        self.tmp.cleanup()

    def guide(self, file_path, session="s1", tool_name="Edit"):
        key = "notebook_path" if tool_name == "NotebookEdit" else "file_path"
        event = {"session_id": session, "cwd": str(self.root), "hook_event_name": "PreToolUse", "tool_name": tool_name,
                 "tool_input": {key: str(file_path)}}
        completed = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True, env=self.env)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def test_the_first_edit_of_a_harness_file_in_a_session_gets_the_rules_once(self):
        self.assertIsNone(self.guide(self.root / "README.md"))
        answer = self.guide(self.root / "skills" / "checkout" / "SKILL.md")["hookSpecificOutput"]
        self.assertEqual(answer["permissionDecision"], "deny")
        self.assertIn("# Harness files", answer["permissionDecisionReason"])
        self.assertIsNone(self.guide(self.root / "CLAUDE.md"))
        self.assertIsNotNone(self.guide(self.root / "CLAUDE.md", session="s2"))

    def test_a_relative_path_counts_from_the_session_folder(self):
        self.assertIsNotNone(self.guide("CLAUDE.md"))

    def test_the_list_holds_the_harness_files_of_the_repository(self):
        listed = subprocess.run([sys.executable, str(SCRIPT), "list", "--root", str(self.root)], capture_output=True,
                                text=True, check=True).stdout.split()
        self.assertEqual(listed, ["CLAUDE.md", "skills/checkout/SKILL.md"])

    def command(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), *arguments, "--root", str(self.root)], capture_output=True, text=True,
                              check=True, env={**self.env, "KULMINE_STYLE": "on"}).stdout.splitlines()

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def test_the_list_leaves_out_copied_libraries(self):
        self.write("vendor/till/AGENTS.md", "# Till\n")
        self.write("vendor/till/CLAUDE.md", "- Count the coins.\n")
        self.assertEqual(self.command("list"), ["CLAUDE.md", "skills/checkout/SKILL.md"])
        self.assertEqual(self.command("claude-md"), ["CLAUDE.md"])

    def test_a_claude_md_is_clean_with_the_import_alone(self):
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("clients/fruit/CLAUDE.md", "<!-- Shared with every agent. -->\n@./AGENTS.md\n")
        self.write(".claude/CLAUDE.md", "@../AGENTS.md\n")
        self.write("CLAUDE.local.md", "- My notes are in ~/notes.\n")
        self.write("docs/AGENTS.md", "- Write in English.\n")
        (self.root / "docs" / "CLAUDE.md").symlink_to("AGENTS.md")
        self.assertEqual(self.command("claude-md"), [])

    def test_the_text_of_a_claude_md_moves_to_the_agents_md_beside_it(self):
        self.write("clients/fruit/CLAUDE.md", "@AGENTS.md\n\n# Fruit\n\n- Sell pears.\n")
        self.write("clients/fruit/AGENTS.md", "- Weigh them.\n")
        self.write("CLAUDE.local.md", "- My notes are in ~/notes.\n")
        self.assertEqual(self.command("claude-md"), ["CLAUDE.md", "clients/fruit/CLAUDE.md"])
        self.assertEqual(self.read("CLAUDE.md"), "- Run the tests.\n")
        self.command("claude-md", "--move")
        self.assertEqual((self.read("CLAUDE.md"), self.read("AGENTS.md")), ("@AGENTS.md\n", "- Run the tests.\n"))
        self.assertEqual((self.read("clients/fruit/CLAUDE.md"), self.read("clients/fruit/AGENTS.md")),
                         ("@AGENTS.md\n", "- Weigh them.\n\n# Fruit\n\n- Sell pears.\n"))
        self.assertEqual(self.read("CLAUDE.local.md"), "- My notes are in ~/notes.\n")
        self.assertEqual(self.command("claude-md", "--move"), [])

    def test_a_claude_md_in_the_claude_folder_imports_the_agents_md_of_the_project(self):
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write(".claude/CLAUDE.md", "- Sell pears.\n")
        self.command("claude-md", "--move")
        self.assertEqual((self.read(".claude/CLAUDE.md"), self.read("AGENTS.md")), ("@../AGENTS.md\n", "- Sell pears.\n"))

    def given(self, config):
        self.write(".kulmine/config.json", json.dumps(config))
        given_lines = self.command("given")
        return [Path(path).relative_to(harness_files.PLUGIN).as_posix() for path in given_lines[:given_lines.index("")]]

    def test_the_given_rules_end_with_the_ones_from_the_project_configuration(self):
        self.write(".kulmine/config.json", json.dumps({"language": "it", "tracker": {"kind": "linear", "team": "SHOP"}}))
        printed_text = "\n".join(self.command("given"))
        self.assertIn("team SHOP", printed_text)
        self.assertIn("issue tracker (titles, descriptions, comments) in `it`", printed_text)

    def test_the_given_rules_are_the_ones_of_the_parts_the_project_keeps_on(self):
        with_everything = self.given({"tracker": {"kind": "linear", "team": "SHOP"}})
        for path in ("rules/behavior.md", "rules/kb.md", "hooks/chat/rules.md", "hooks/git/rules.md", "skills/issue-tracking/SKILL.md"):
            self.assertIn(path, with_everything)
        # A skill the user alone starts gives its rules to no other session.
        self.assertNotIn("skills/critique/SKILL.md", with_everything)
        with_less = self.given({"tracker": None, "settings": {"commits": "off", "kb_notes": "off"}})
        self.assertEqual(set(with_everything) - set(with_less),
                         {"rules/kb.md", "hooks/kb/rules.md", "hooks/git/rules.md", "skills/issue-tracking/SKILL.md"})

    def test_the_given_rules_on_solutions_are_the_ones_the_sessions_get(self):
        self.assertIn("rules/solutions.md", self.given({}))
        with_mvp = self.given({"settings": {"solutions": "mvp"}})
        self.assertIn("skills/project-files/mvp.md", with_mvp)
        self.assertNotIn("rules/solutions.md", with_mvp)
        self.write("PRODUCT.md", "# Shop\n\n## Scale\n\nBuild for ten shops.\n")
        self.assertNotIn("rules/solutions.md", self.given({}))
        self.assertIn("Build for ten shops.", self.command("given"))

    def test_an_import_in_a_comment_or_a_code_block_is_text(self):
        text = ("<!--\n@AGENTS.md\n-->\n# Shop\n\n```\n@AGENTS.md\n```\n\n````\n```\n@AGENTS.md\n```\n@AGENTS.md\n````\n\nAs in\n\n"
                "    @AGENTS.md\n\n~~~\n@AGENTS.md\n~~~")
        self.write("CLAUDE.md", f"@AGENTS.md\n{text}\n")
        self.command("claude-md", "--move")
        self.assertEqual((self.read("CLAUDE.md"), self.read("AGENTS.md")), ("@AGENTS.md\n", f"{text}\n"))

    def test_a_linked_claude_md_leaves_its_target_alone(self):
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("docs/shop.md", "- Sell pears.\n")
        (self.root / "docs" / "CLAUDE.md").symlink_to("shop.md")
        self.assertEqual(self.command("claude-md", "--move"), [])
        self.assertEqual(self.read("docs/shop.md"), "- Sell pears.\n")

    def test_each_hook_with_rules_serves_a_known_part(self):
        sys.path.insert(0, str(HERE.parent))
        import settings
        self.assertLessEqual(set(harness_files.SETTING_BY_HOOK.values()), set(settings.SETTING_BY_KEY))
        for hook in harness_files.SETTING_BY_HOOK:
            self.assertTrue((HERE.parent / hook / "rules.md").is_file(), hook)

    def test_an_edit_of_a_harness_file_is_checked_against_the_harness_rules(self):
        import judge_text
        import judges
        for file_path, judge in ((self.root / "CLAUDE.md", judges.HARNESS_EDIT_JUDGE),
                                 (self.root / "README.md", judges.EDIT_JUDGE)):
            event = {"hook_event_name": "PostToolUse", "tool_name": "Edit",
                     "tool_input": {"file_path": str(file_path), "old_string": "", "new_string": "Ship it."}}
            self.assertIs(judge_text.judged_call(event)[0], judge, file_path.name)
        self.assertIn("## Placement", judges.judge_prompt(judges.HARNESS_EDIT_JUDGE))


if __name__ == "__main__":
    unittest.main()
