#!/usr/bin/env python3
"""The text judge: one judgment per target, then only a check that the quoted words are gone, under a limit per
turn. Run with `python3 -I -m unittest discover -s hooks/judge`."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_text import MAX_BLOCKS_PER_FILE  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "judge_text.py"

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
        self.assertEqual(n_of_blocks, MAX_BLOCKS_PER_FILE)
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


if __name__ == "__main__":
    unittest.main()
