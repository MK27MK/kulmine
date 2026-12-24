import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from require_verification import MAX_ROUNDS, is_code  # noqa: E402
from transcript import is_writing_tool  # noqa: E402

SCRIPT = Path(__file__).parent / "require_verification.py"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def write_transcript(folder: Path, entries: list[dict]) -> str:
    path = folder / "transcript.jsonl"
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
    return str(path)


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "app"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "Test")
        (self.repo / "app.py").write_text("print('v1')\n")
        (self.repo / "README.md").write_text("docs\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "start")
        self.env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(SCRIPT.parents[2]), "CLAUDE_PLUGIN_DATA": str(base / "data")}
        self.env.pop("KULMINE_VERIFY", None)
        self.transcript = write_transcript(base, [
            {"type": "user", "message": {"role": "user", "content": "Make the export button work"}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}},
        ])
        self.run_hook("SessionStart")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text, tool_input=None):
        """Write `name` in the repo, with the session's `Write` call for it in the transcript."""
        (self.repo / name).write_text(text)
        tool_input = tool_input or {"file_path": str(self.repo / name), "content": text}
        tool_use = {"type": "tool_use", "id": f"w{name}", "name": "Bash" if "command" in tool_input else "Write",
                    "input": tool_input}
        with open(self.transcript, "a") as transcript:
            transcript.write(json.dumps({"type": "assistant", "message": {"role": "assistant",
                                                                         "content": [tool_use]}}) + "\n")

    def add_skill(self):
        skill = self.repo / ".claude" / "skills" / "verify" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("Start with `python3 app.py`.\n")

    def run_hook(self, event_name, env=None, **fields):
        event = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": event_name,
                 "transcript_path": self.transcript, **fields}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True, env=env or self.env)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def stop(self, **fields):
        event = {"stop_hook_active": False, "last_assistant_message": "Done.", "background_tasks": [],
                 "session_crons": [], **fields}
        return self.run_hook("Stop", **event)

    def verdict(self, report):
        return self.run_hook("SubagentStop", agent_type="kulmine:verifier", last_assistant_message=report,
                             agent_transcript_path="")

    def test_unchanged_code_ends_the_turn(self):
        self.add_skill()
        (self.repo / "README.md").write_text("more docs\n")
        self.assertIsNone(self.stop())

    def test_changed_code_needs_a_verifier(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        reason = self.stop()["reason"]
        self.assertIn("kulmine:verifier", reason)
        self.assertIn("app.py", reason)

    def test_pass_for_the_current_code_ends_the_turn(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.verdict("All flows work.\n\nVerdict: PASS"))
        self.assertIsNone(self.stop())
        self.write("app.py", "print('v3')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_a_turn_that_changes_no_code_ends_even_with_unverified_code(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        self.assertIsNotNone(self.stop())
        self.run_hook("UserPromptSubmit", prompt="What does the hook do?")
        self.assertIsNone(self.stop())
        self.write("app.py", "print('v3')\n")
        self.assertIn("app.py", self.stop()["reason"])

    def test_only_the_files_changed_in_the_turn_are_listed(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        self.run_hook("UserPromptSubmit", prompt="Add a server")
        self.write("server.py", "print('server')\n")
        reason = self.stop()["reason"]
        self.assertIn("server.py", reason)
        self.assertNotIn("app.py", reason)

    def test_code_another_session_wrote_ends_the_turn(self):
        self.add_skill()
        (self.repo / "app.py").write_text("print('written by another session')\n")
        self.assertIsNone(self.stop())

    def test_code_a_shell_command_wrote_counts(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n", {"command": "sed -i '' 's/v1/v2/' app.py"})
        self.assertIn("app.py", self.stop()["reason"])

    def test_code_a_subagent_wrote_counts(self):
        self.add_skill()
        main_transcript = self.transcript
        subagents = Path(main_transcript).with_suffix("") / "subagents"
        subagents.mkdir(parents=True)
        self.transcript = str(subagents / "agent-a1.jsonl")
        self.write("app.py", "print('v2')\n")
        self.transcript = main_transcript
        self.assertIn("app.py", self.stop()["reason"])

    def test_a_git_checkout_claims_every_changed_file(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n", {"command": "git checkout other-branch"})
        self.assertIn("app.py", self.stop()["reason"])

    def test_committed_code_still_counts(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        git(self.repo, "commit", "-q", "-am", "change")
        self.assertIsNotNone(self.stop())

    def test_fail_sends_the_report_back_until_the_round_cap(self):
        self.add_skill()
        for n_of_round in range(1, MAX_ROUNDS + 1):
            self.write("app.py", f"print({n_of_round})\n")
            self.verdict("The export button does nothing.\n\nVerdict: FAIL")
            reason = self.stop()
            if n_of_round < MAX_ROUNDS:
                self.assertIn("export button does nothing", reason["reason"])
            else:
                self.assertIsNone(reason)

    def test_report_without_verdict_is_sent_back(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        self.assertEqual(self.verdict("Looks fine.")["decision"], "block")
        self.assertIsNotNone(self.stop())

    def test_a_verifier_without_verdict_is_sent_back_at_most_twice(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        hook_outputs = [self.verdict("Looks fine.") for _ in range(4)]
        self.assertEqual(sum(1 for hook_output in hook_outputs if hook_output), 2)

    def test_missing_skill_is_asked_once_then_the_verifier_runs_anyway(self):
        self.write("app.py", "print('v2')\n")
        self.assertIn("/verify", self.stop()["reason"])
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_paused_turn_ends_and_a_closing_question_does_not(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.stop(background_tasks=[{"id": "1", "type": "subagent", "agent_type": "kulmine:verifier"}]))
        self.assertIsNotNone(self.run_hook("Stop", last_assistant_message="Which store should the export use?"))

    def test_verifier_gets_the_users_request(self):
        context = self.run_hook("SubagentStart", agent_type="kulmine:verifier")
        self.assertIn("> Make the export button work", context["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.run_hook("SubagentStart", agent_type="Explore"))

    def test_silent_while_the_session_has_turned_verification_off(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        switch = Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify" / "off" / "s1"
        switch.parent.mkdir(parents=True)
        switch.write_text("")
        self.assertIsNone(self.stop())
        switch.unlink()
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_silent_outside_a_plugin_install(self):
        self.add_skill()
        self.write("app.py", "print('v2')\n")
        env = {key: value for key, value in self.env.items() if key != "CLAUDE_PLUGIN_ROOT"}
        self.assertIsNone(self.run_hook("Stop", env=env, last_assistant_message="Done."))


class Classification(unittest.TestCase):
    def test_code_files(self):
        self.assertTrue(is_code("frontend/src/chart.tsx"))
        self.assertTrue(is_code("backend/pyproject.toml"))
        self.assertTrue(is_code("app/home.html"))
        self.assertFalse(is_code(".kulmine/pages/report/done.html"))
        self.assertFalse(is_code("docs/guide.py"))
        self.assertFalse(is_code(".claude/skills/verify/SKILL.md"))
        self.assertFalse(is_code("README.md"))


class WritingTools(unittest.TestCase):
    def test_a_linear_write_is_work_and_a_read_is_not(self):
        for tool_name in ("save_issue", "CreateIssue", "BulkUpdateIssue", "PostComment", "UpsertProjectUpdateDraft"):
            self.assertTrue(is_writing_tool({"name": f"mcp__linear-acme__{tool_name}"}), tool_name)
        for tool_name in ("get_issue", "RetrieveEntities", "SearchEntities", "ListIssues"):
            self.assertFalse(is_writing_tool({"name": f"mcp__linear-acme__{tool_name}"}), tool_name)


if __name__ == "__main__":
    unittest.main()
