#!/usr/bin/env python3
"""The text judge: one judgment per target, then only a check that the quoted words are gone, under a limit per
turn. Run with `python3 -I -m unittest discover -s hooks/judge`."""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_text import MAX_BLOCKS_PER_TARGET  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "judge_text.py"
HOOKS_JSON = SCRIPT.parents[1] / "hooks.json"

# A stand-in for `claude -p` that flags every quote in `FAKE_QUOTES` (separated by `|`) found in the prompt, and logs
# each call.
FAKE_JUDGE = """#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
with open(os.environ["FAKE_JUDGE_LOG"], "a") as log:
    log.write("call\\n")
quotes = [quote for quote in os.environ["FAKE_QUOTES"].split("|") if quote and quote in prompt]
violations = [{"quote": quote, "rule": "Use the shortest form", "rewrite": "short"} for quote in quotes]
print(json.dumps({"is_error": False, "structured_output": {"ok": not violations, "violations": violations}}))
"""


class JudgeText(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        judge = base / "judge.py"
        judge.write_text(FAKE_JUDGE)
        judge.chmod(judge.stat().st_mode | stat.S_IEXEC)
        self.judge_log = base / "judge.log"
        self.doc = base / "notes.md"
        self.transcript = base / "transcript.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "uuid": "u1",
                                               "message": {"role": "user", "content": "Write the notes"}}) + "\n")
        self.env = {**os.environ, "KULMINE_JUDGE_COMMAND": str(judge), "FAKE_JUDGE_LOG": str(self.judge_log),
                    "FAKE_QUOTES": "in order to|at this point in time", "CLAUDE_PLUGIN_DATA": str(base / "plugin"),
                    "HOME": str(base)}
        self.home = base

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text, file_path=None):
        file_path = file_path or self.doc
        Path(file_path).write_text(text)
        return self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Write",
                              "tool_input": {"file_path": str(file_path), "content": text}})

    def publish(self, tool_name, tool_input):
        """The hook's answer to a call, or None when no matcher in `hooks.json` sends the call to the hook."""
        groups = json.loads(HOOKS_JSON.read_text())["hooks"]["PreToolUse"]
        if not any(re.search(group["matcher"], tool_name) for group in groups if "judge_text" in str(group["hooks"])):
            return None
        return self.run_hook({"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input})

    def run_hook(self, event):
        event = {"session_id": "s1", "transcript_path": str(self.transcript), **event}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True, env=self.env)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def n_of_judge_calls(self):
        return len(self.judge_log.read_text().splitlines()) if self.judge_log.exists() else 0

    def test_clean_text_passes(self):
        self.assertIsNone(self.write("We cache the answer.\n"))

    def test_the_texts_of_a_json_file_are_judged_and_its_settings_cost_no_judgment(self):
        map_file = self.home / "map.json"

        def write_map(source):
            map_file.write_text(source)
            return self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Write", "cwd": str(self.home),
                                  "tool_input": {"file_path": str(map_file), "content": source}})
        self.assertIsNone(write_map('{"timeout": 5, "file": "app/kb.py"}'))
        self.assertEqual(self.n_of_judge_calls(), 0)
        self.assertIn("in order to", write_map('{"says": "It caches in order to save time."}')["reason"])
        self.assertIsNone(write_map('{"says": "It caches the answer."}'))
        self.assertEqual(self.n_of_judge_calls(), 1)

    def test_a_fix_is_checked_by_code_and_raises_nothing_new(self):
        self.assertIn("in order to", self.write("We cache it in order to save time.\n")["reason"])
        self.assertIsNone(self.write("We cache it to save time at this point in time.\n"))
        self.assertEqual(self.n_of_judge_calls(), 1)

    def test_an_unfixed_finding_is_sent_back_until_the_limit(self):
        hook_outputs = [self.write("We cache it in order to save time.\n") for _ in range(5)]
        n_of_blocks = sum(1 for hook_output in hook_outputs if hook_output)
        self.assertEqual(n_of_blocks, MAX_BLOCKS_PER_TARGET)
        logged = (self.home / ".kulmine" / "text-unresolved.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(logged[0])["violations"][0]["quote"], "in order to")

    def test_a_quote_missing_from_the_text_is_dropped(self):
        self.env["FAKE_QUOTES"] = "We cache"
        self.assertIsNotNone(self.write("We cache it.\n"))
        self.env["FAKE_QUOTES"] = "words nobody wrote"
        self.assertIsNone(self.write("Other text.\n", self.home / "other.md"))

    def test_the_file_name_of_a_new_agent_hook_is_judged(self):
        (self.home / ".git").mkdir()
        self.env["FAKE_QUOTES"] = "formatter.py"
        project_hooks, plugin_hooks, react_hooks = (self.home / folder for folder in (".claude/hooks", "hooks/style", "src/hooks"))
        for folder in (project_hooks, plugin_hooks, react_hooks):
            folder.mkdir(parents=True)
        (self.home / "hooks" / "hooks.json").write_text("{}")
        self.assertIn("formatter.py", self.write("import json\n", project_hooks / "formatter.py")["reason"])
        self.assertIsNotNone(self.write("import json\n", plugin_hooks / "formatter.py"))
        self.assertIsNone(self.write("import json\n", project_hooks / "format_edited_files.py"))
        # A React hook, a test and an older agent hook keep their names.
        self.assertIsNone(self.write("import json\n", react_hooks / "formatter.py"))
        self.assertIsNone(self.write("import json\n", project_hooks / "test_formatter.py"))
        older_hook = self.home / ".claude" / "hooks" / "older" / "formatter.py"
        self.assertIsNone(self.run_hook({"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_response": {"type": "update"},
                                         "tool_input": {"file_path": str(older_hook), "content": "import json\n"}}))

    def test_files_that_are_not_prose_or_code_are_skipped(self):
        self.assertIsNone(self.write("in order to\n", self.home / "fixture.json"))
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_throwaway_code_is_skipped_and_a_throwaway_page_is_judged(self):
        script = self.home / "measure.py"
        self.assertIsNone(self.write("# in order to\n", script))
        self.assertEqual(self.n_of_judge_calls(), 0)
        self.assertIsNotNone(self.write("<p>in order to</p>\n", self.home / "report.html"))
        (self.home / ".git").mkdir()
        self.assertIsNotNone(self.write("# in order to\n", script))

    def test_a_broken_judge_lets_the_edit_pass(self):
        self.env["KULMINE_JUDGE_COMMAND"] = str(self.home / "no-such-judge")
        self.assertIsNone(self.write("We cache it in order to save time.\n"))

    def test_a_new_turn_judges_again(self):
        self.write("We cache it in order to save time.\n")
        self.write("We cache it in order to save time.\n")
        with self.transcript.open("a") as transcript:
            transcript.write(json.dumps({"type": "user", "uuid": "u2",
                                         "message": {"role": "user", "content": "Again"}}) + "\n")
        self.assertIsNotNone(self.write("We cache it in order to save time.\n"))

    def test_a_commit_message_is_denied_then_rechecked_by_code(self):
        denial = self.publish("Bash", {"command": "git commit -m 'Cache it in order to save time'"})
        self.assertEqual(denial["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.publish("Bash", {"command": "git commit -m 'Cache it at this point in time'"}))
        self.assertEqual(self.n_of_judge_calls(), 1)

    def test_a_publish_is_denied_at_most_the_limit(self):
        hook_outputs = [self.publish("Bash", {"command": "cd repo && git commit -m 'in order to'"}) for _ in range(5)]
        self.assertEqual(sum(1 for hook_output in hook_outputs if hook_output), MAX_BLOCKS_PER_TARGET)

    def test_every_text_of_a_turn_is_judged_by_itself(self):
        description_by_title = {
            "Checkout: accept a coupon": "The customer types a code in order to pay less.",
            "Search: index product reviews": "In every review we look for words in order to find its product.",
            "Refunds: show the amount": "The screen names the sum given back, in order to avoid calls.",
            "Stock: warn before it runs out": "An email goes to the owner in order to reorder early.",
        }
        denials = [self.publish("mcp__linear-acme__CreateIssue", {"title": title, "description": description})
                   for title, description in description_by_title.items()]
        denials += [self.publish("Bash", {"command": f'git commit -m "{title}" -m "{description}"'})
                    for title, description in description_by_title.items()]
        self.assertTrue(all(denials))
        self.assertEqual(self.n_of_judge_calls(), len(denials))
        for title, description in reversed(description_by_title.items()):
            rewritten = {"title": title, "description": description.replace("in order to", "to")}
            self.assertIsNone(self.publish("mcp__linear-acme__CreateIssue", rewritten))
        self.assertEqual(self.n_of_judge_calls(), len(denials))

    def test_a_fix_raises_nothing_new_after_another_text_went_out(self):
        coupon = {"title": "Checkout: accept a coupon", "description": "A customer types a code in order to pay less."}
        stock = {"title": "Stock: warn before it runs out", "description": "An email goes to the owner on Monday."}
        self.assertIsNotNone(self.publish("mcp__linear-acme__CreateIssue", coupon))
        self.assertIsNone(self.publish("mcp__linear-acme__CreateIssue", stock))
        coupon["description"] = "A customer types a code to pay less at this point in time."
        self.assertIsNone(self.publish("mcp__linear-acme__CreateIssue", coupon))
        self.assertEqual(self.n_of_judge_calls(), 2)

    def test_text_written_to_linear_is_judged_before_it_goes_out(self):
        issue = {"id": "cae7586c-c76c-4523-8450-54210496fe54"}
        prose = "We cache in order to win"
        operations = [{"type": "replace", "value": prose}]
        for tool_name, tool_input in {
            "CreateIssue": {"title": "Cache", "description": prose, "team": {"key": "ENG"}},
            "UpdateIssue": {"issue": issue, "description": operations},
            "BulkUpdateIssue": {"issues": [issue], "title": [{"type": "append", "value": prose}]},
            "PostComment": {"body": prose, "target": {"type": "Issue", **issue}},
            "EditComment": {"comment": issue, "body": prose},
            "CreateDocument": {"title": "Cache", "content": prose},
            "UpdateDocument": {"document": issue, "content": operations},
            "CreateProject": {"name": "Cache", "milestones": [{"name": "First", "description": prose}]},
            "CreateProjectUpdate": {"projectId": issue["id"], "body": prose},
            "save_issue": {"title": "Cache", "description": prose},
            "save_comment": {"body": prose},
            "save_document": {"title": "Cache", "content": prose},
        }.items():
            with self.subTest(tool_name):
                denial = self.publish(f"mcp__linear-acme__{tool_name}", tool_input)
                self.assertIsNotNone(denial)
                self.assertEqual(denial["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn("in order to", denial["hookSpecificOutput"]["permissionDecisionReason"])

    def test_the_name_of_a_project_milestone_or_initiative_is_judged_as_its_title(self):
        title = "Cache in order to win"
        for tool_name, tool_input in {
            "CreateProject": {"name": "Cache", "milestones": [{"name": title}]},
            "UpdateProject": {"project": {"id": "x"}, "name": title},
            "CreateProjectMilestone": {"project": {"id": "x"}, "name": title},
            "UpdateInitiative": {"initiative": {"id": "x"}, "name": title},
        }.items():
            with self.subTest(tool_name):
                self.assertIsNotNone(self.publish(f"mcp__linear-acme__{tool_name}", tool_input))
        icon = {"type": "builtin", "name": "in order to"}
        self.assertIsNone(self.publish("mcp__linear-acme__CreateInitiative", {"name": "Cache", "icon": icon}))

    def test_a_patch_is_judged_on_the_lines_it_adds(self):
        def update(patch):
            return self.publish("mcp__linear-acme__UpdateIssue",
                                {"issue": {"id": "x"}, "description": [{"type": "patch", "value": patch}]})
        self.assertIsNone(update("@@\n in order to stay\n-We cache in order to win\n+We cache to win"))
        self.assertIsNotNone(update("@@\n-We cache to win\n+We cache in order to win"))

    def test_a_linear_call_without_prose_is_not_judged(self):
        self.assertIsNone(self.publish("mcp__linear-acme__UpdateIssue",
                                       {"issue": {"id": "x"}, "state": {"name": "in order to"}}))
        self.assertIsNone(self.publish("mcp__linear-acme__RetrieveEntities", {"title": "in order to"}))
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_other_shell_commands_are_skipped(self):
        self.assertIsNone(self.publish("Bash", {"command": "echo 'in order to' && git status"}))
        self.assertEqual(self.n_of_judge_calls(), 0)


if __name__ == "__main__":
    unittest.main()
