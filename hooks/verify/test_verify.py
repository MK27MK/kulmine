import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import code_snapshot  # noqa: E402
from code_snapshot import MAX_DIFF_CHARS, MAX_KEPT_BYTES, diff_since, is_code, snapshot  # noqa: E402
from require_verification import MAX_OTHER_FILES, MAX_ROUNDS  # noqa: E402
from transcript import is_writing_tool  # noqa: E402
from user_requests import MAX_MESSAGES_CHARS  # noqa: E402

HOOKS = Path(__file__).resolve().parents[1]
PASS = "All flows work.\n\nVerdict: PASS"
FAIL = "The export button does nothing.\n\nVerdict: FAIL"

# A stand-in for `claude -p`: logs each prompt and prints `FAKE_ANSWER`, the whole answer of the command.
FAKE_JUDGE = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_JUDGE_LOG"], "a") as log:
    log.write(json.dumps(sys.stdin.read()) + "\\n")
print(os.environ["FAKE_ANSWER"])
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class Session(unittest.TestCase):
    """A session in a throwaway repository, each event sent to the hook through `run_hook.py`, as Claude Code does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo = base / "app"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "Test")
        (self.repo / "app.py").write_text("print('v1')\n")
        (self.repo / "README.md").write_text("docs\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "start")
        judge = base / "judge.py"
        judge.write_text(FAKE_JUDGE)
        judge.chmod(judge.stat().st_mode | stat.S_IEXEC)
        self.judge_log = base / "judge.log"
        self.env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(HOOKS.parent), "CLAUDE_PLUGIN_DATA": str(base / "data"),
                    "HOME": str(base), "KULMINE_JUDGE_COMMAND": str(judge), "FAKE_JUDGE_LOG": str(self.judge_log)}
        for name in ("KULMINE_VERIFY", "KULMINE_HOOKS", "CLAUDE_CODE_REMOTE"):
            self.env.pop(name, None)
        self.judge_says(is_skipped=False)
        self.transcript = base / "transcript.jsonl"
        self.session_id, self.n_of_prompts = "s1", 0
        self.log({"type": "user", "message": {"role": "user", "content": "Make the export button work"}},
                 {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}})
        self.run_hook("SessionStart")

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, *entries):
        with self.transcript.open("a") as transcript:
            transcript.write("".join(json.dumps(entry) + "\n" for entry in entries))

    def write(self, name, text, tool_input=None):
        """Write `name` in the repo, with the session's `Write` call for it in the transcript."""
        (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / name).write_text(text)
        tool_input = tool_input or {"file_path": str(self.repo / name), "content": text}
        tool_use = {"type": "tool_use", "id": f"w{name}", "name": "Bash" if "command" in tool_input else "Write",
                    "input": tool_input}
        self.log({"type": "assistant", "message": {"role": "assistant", "content": [tool_use]}})

    def choose(self, option):
        (self.repo / ".kulmine").mkdir(exist_ok=True)
        (self.repo / ".kulmine" / "config.json").write_text(json.dumps({"settings": {"verification": option}}))

    def judge_says(self, is_skipped, reason="it changes behavior", is_small=False):
        verdict = {"ok": is_skipped, "reason": reason, "is_small": is_small}
        self.env["FAKE_ANSWER"] = json.dumps({"is_error": False, "structured_output": verdict})

    def questions(self):
        """The JSON on the last line of each prompt the judge received."""
        if not self.judge_log.exists():
            return []
        return [json.loads(json.loads(prompt).splitlines()[-1]) for prompt in self.judge_log.read_text().splitlines()]

    def run_script(self, script, event=None):
        completed = subprocess.run([sys.executable, str(HOOKS / "run_hook.py"), script],
                                   input=json.dumps(event or {}), capture_output=True, text=True, check=True, env=self.env,
                                   cwd=self.repo)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def run_hook(self, event_name, **fields):
        return self.run_script("verify/require_verification.py", {
            "session_id": self.session_id, "cwd": str(self.repo), "hook_event_name": event_name,
            "transcript_path": str(self.transcript), **fields})

    def type_prompt(self, words):
        """The user types `words` while the session is idle."""
        self.n_of_prompts += 1
        self.run_hook("UserPromptSubmit", prompt=words, prompt_id=f"p{self.n_of_prompts}")
        self.log({"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": words}})

    def stop(self, **fields):
        return self.run_hook("Stop", **{"stop_hook_active": False, "last_assistant_message": "Done.",
                                        "background_tasks": [], "session_crons": [], **fields})

    def verdict(self, report, **fields):
        return self.run_hook("SubagentStop", agent_type="kulmine:verifier", last_assistant_message=report,
                             agent_transcript_path="", **fields)

    def verifier_starts(self, agent_id):
        """The context the verifier `agent_id` starts with."""
        hook_output = self.run_hook("SubagentStart", agent_type="kulmine:verifier", agent_id=agent_id)
        return hook_output["hookSpecificOutput"]["additionalContext"]

    def add_worktree(self, branch="export"):
        """A new worktree beside the checkout, on its own branch."""
        git(self.repo, "worktree", "add", "-q", "-b", branch, str(self.repo.parent / branch))
        return self.repo.parent / branch


class Verifier(Session):
    def test_unchanged_code_ends_the_turn(self):
        (self.repo / "README.md").write_text("more docs\n")
        self.assertIsNone(self.stop())

    def test_changed_code_needs_a_verifier(self):
        self.write("app.py", "print('v2')\n")
        reason = self.stop()["reason"]
        self.assertIn("kulmine:verifier", reason)
        self.assertIn("app.py", reason)

    def test_pass_for_the_current_code_ends_the_turn(self):
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.verdict(PASS))
        self.assertIsNone(self.stop())
        self.write("app.py", "print('v3')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_a_pass_covers_the_code_the_verifier_found_as_it_started(self):
        self.write("app.py", "print('v2')\n")
        self.run_hook("SubagentStart", agent_type="kulmine:verifier", agent_id="v1")
        self.write("app.py", "print('v3')\n")
        self.verdict(PASS, agent_id="v1")
        self.assertIn("app.py", self.stop()["reason"])

    def test_a_turn_that_changes_no_code_ends_even_with_unverified_code(self):
        self.write("app.py", "print('v2')\n")
        self.assertIsNotNone(self.stop())
        self.type_prompt("What does the hook do?")
        self.assertIsNone(self.stop())
        self.write("app.py", "print('v3')\n")
        self.assertIn("app.py", self.stop()["reason"])

    def test_only_the_files_changed_in_the_turn_are_listed(self):
        self.write("app.py", "print('v2')\n")
        self.type_prompt("Add a server")
        self.write("server.py", "print('server')\n")
        reason = self.stop()["reason"]
        self.assertIn("server.py", reason)
        self.assertNotIn("app.py", reason)

    def test_code_another_session_wrote_ends_the_turn(self):
        (self.repo / "app.py").write_text("print('written by another session')\n")
        self.assertIsNone(self.stop())

    def test_a_merge_of_the_user_while_a_command_runs_ends_the_turn(self):
        git(self.repo, "switch", "-q", "-c", "export")
        (self.repo / "app.py").write_text("print('merged')\n")
        git(self.repo, "commit", "-q", "-am", "export")
        git(self.repo, "switch", "-q", "-")
        self.type_prompt("Is the export ready?")
        for command in ("grep -rn 'print' app.py > /dev/null", "npm run format"):
            self.log({"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": f"w{command}", "name": "Bash", "input": {"command": command}}]}})
        git(self.repo, "merge", "-q", "export")
        self.assertIsNone(self.stop())

    def test_code_a_shell_command_wrote_counts(self):
        self.write("app.py", "print('v2')\n", {"command": "sed -i '' 's/v1/v2/' app.py"})
        self.assertIn("app.py", self.stop()["reason"])

    def test_code_a_subagent_wrote_counts(self):
        main_transcript = self.transcript
        self.transcript = main_transcript.with_suffix("") / "subagents" / "agent-a1.jsonl"
        self.transcript.parent.mkdir(parents=True)
        self.write("app.py", "print('v2')\n")
        self.transcript = main_transcript
        self.assertIn("app.py", self.stop()["reason"])

    def test_a_git_checkout_claims_every_changed_file(self):
        self.write("app.py", "print('v2')\n", {"command": "git checkout other-branch"})
        self.assertIn("app.py", self.stop()["reason"])

    def test_committed_code_still_counts(self):
        self.write("app.py", "print('v2')\n")
        git(self.repo, "commit", "-q", "-am", "change")
        self.assertIsNotNone(self.stop())

    def test_code_in_the_first_commit_of_a_repository_counts(self):
        for repo_name, is_made_during_the_turn in (("shop", False), ("blog", True)):
            with self.subTest(is_made_during_the_turn=is_made_during_the_turn):
                self.session_id, self.repo = repo_name, self.repo.parent / repo_name
                self.repo.mkdir()
                if not is_made_during_the_turn:
                    git(self.repo, "init", "-q")
                self.run_hook("SessionStart")
                self.type_prompt("Build it from scratch")
                if is_made_during_the_turn:
                    git(self.repo, "init", "-q")
                self.write("app.py", "print('v1')\n")
                git(self.repo, "add", ".")
                git(self.repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m",
                    "start")
                self.write("server.py", "print('server')\n")
                reason, question = self.stop()["reason"], self.questions()[-1]
                for path, line in (("app.py", "+print('v1')"), ("server.py", "+print('server')")):
                    self.assertIn(path, reason)
                    self.assertIn(line, question["diff"])

    def test_code_in_a_worktree_the_session_enters_during_the_turn_counts(self):
        self.type_prompt("Make the export button work")
        self.repo = self.add_worktree()
        self.write("app.py", "print('v2')\n")
        git(self.repo, "commit", "-q", "-am", "change")
        self.write("server.py", "print('server')\n")
        self.run_hook("UserPromptSubmit", prompt="In CSV, please", prompt_id=f"p{self.n_of_prompts}")
        reason, question = self.stop()["reason"], self.questions()[0]
        for path, line in (("app.py", "+print('v2')"), ("server.py", "+print('server')")):
            self.assertIn(path, reason)
            self.assertIn(line, question["diff"])
        self.type_prompt("What does the hook do?")
        self.assertIsNone(self.stop())

    def test_code_that_passed_in_a_worktree_stays_passed_once_merged(self):
        checkout = self.repo
        self.type_prompt("Make the export button work")
        self.repo = self.add_worktree()
        self.write("app.py", "print('v2')\n")
        git(self.repo, "commit", "-q", "-am", "change")
        self.assertIsNotNone(self.stop())
        self.verdict(PASS)
        self.type_prompt("Merge it")
        self.repo = checkout
        git(self.repo, "merge", "-q", "export")
        self.write("app.py", "print('v2')\n", {"command": "git merge export"})
        self.assertIsNone(self.stop())
        self.write("app.py", "print('v3')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_the_unfinished_work_of_a_checkout_the_session_enters_does_not_count(self):
        checkout = self.repo
        (checkout / "coupon.py").write_text("print('coupon')\n")
        os.utime(checkout / "coupon.py", (0, 0))
        self.session_id, self.repo = "s2", self.add_worktree()
        self.run_hook("SessionStart")
        self.type_prompt("Merge the export")
        self.repo = checkout
        self.write("app.py", "print('v2')\n", {"command": "git merge export"})
        reason = self.stop()["reason"]
        self.assertIn("app.py", reason)
        self.assertNotIn("coupon.py", reason)

    def test_a_visit_to_a_worktree_keeps_the_turns_of_the_checkout(self):
        checkout, worktree = self.repo, self.add_worktree()
        self.type_prompt("Give 10% off the cart")
        self.write("app.py", "print('10% off')\n")
        self.type_prompt("Look at the export branch, then fix the typo in the README")
        self.repo = worktree
        self.run_hook("UserPromptSubmit", prompt="And the date", prompt_id=f"p{self.n_of_prompts}")
        self.repo = checkout
        self.write("README.md", "docs of 2026\n")
        self.assertIsNone(self.stop())

    def test_the_older_commits_of_a_worktree_the_session_enters_do_not_count(self):
        with mock.patch.dict(os.environ, GIT_COMMITTER_DATE="2020-01-01T00:00:00"):
            worktree = self.add_worktree()
            (worktree / "coupon.py").write_text("print('coupon')\n")
            git(worktree, "add", ".")
            git(worktree, "commit", "-q", "-m", "older work")
        self.type_prompt("Go on with the export")
        self.repo = worktree
        self.write("app.py", "print('v2')\n", {"command": "git merge main"})
        reason = self.stop()["reason"]
        self.assertIn("app.py", reason)
        self.assertNotIn("coupon.py", reason)

    def test_code_in_a_file_with_an_accented_name_counts(self):
        self.write("città.py", "print('Roma')\n")
        self.assertIn("città.py", self.stop()["reason"])

    def test_the_state_of_a_session_idle_for_a_month_is_deleted(self):
        folder = Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify"
        self.run_hook("SessionStart", session_id="s2")
        os.utime(folder / "s1.json", (0, 0))
        self.run_hook("SessionStart", session_id="s3")
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["s2.json", "s3.json"])

    def test_a_session_that_started_with_an_earlier_version_goes_on(self):
        state = {"root": str(self.repo), "base_commit": "0" * 40, "turn_start": {}, "verdicts": []}
        (Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify" / "s1.json").write_text(json.dumps(state))
        self.type_prompt("Add a server")
        self.write("server.py", "print('server')\n")
        self.assertIn("server.py", self.stop()["reason"])

    def test_fail_sends_the_report_back_until_the_round_cap(self):
        for n_of_round in range(1, MAX_ROUNDS + 1):
            self.write("app.py", f"print({n_of_round})\n")
            self.verdict(FAIL)
            reason = self.stop()
            if n_of_round < MAX_ROUNDS:
                self.assertIn("export button does nothing", reason["reason"])
            else:
                self.assertIsNone(reason)

    def test_the_next_verifier_gets_the_report_of_the_failed_round(self):
        self.write("app.py", "print('v2')\n")
        self.assertNotIn("export button does nothing", self.verifier_starts("a1"))
        self.verdict(FAIL, agent_id="a1")
        self.write("app.py", "print('v3')\n")
        recheck_context = self.verifier_starts("a2")
        self.assertIn("> Make the export button work", recheck_context)
        self.assertIn("export button does nothing", recheck_context)
        self.verdict(PASS, agent_id="a2")
        self.type_prompt("Add a search field")
        self.assertNotIn("export button does nothing", self.verifier_starts("a3"))

    def test_the_context_of_a_recheck_fits_what_claude_code_shows(self):
        self.type_prompt("Fix the export. " + "x" * 20_000)
        self.write("app.py", "print('v2')\n")
        self.verdict("y" * 20_000 + "\n\nVerdict: FAIL")
        self.assertLess(len(self.verifier_starts("a1")), 10_000)

    def test_verifiers_side_by_side_share_one_round(self):
        self.write("app.py", "print('v2')\n")
        for agent_id in ("a1", "a2"):
            self.verifier_starts(agent_id)
        self.verdict(FAIL, agent_id="a1")
        self.verdict("The search is empty.\n\nVerdict: FAIL", agent_id="a2")
        reason = self.stop()["reason"]
        self.assertIn(f"round 1 of {MAX_ROUNDS}", reason)
        self.assertIn("export button does nothing", reason)
        self.assertIn("search is empty", reason)

    def test_the_rounds_start_over_with_the_next_task(self):
        for prompt in ("Leave the export, add a search field",
                       "Another Claude session sent a message:\nLeave the export, add a search field"):
            with self.subTest(prompt=prompt):
                self.write("app.py", f"print('export', {prompt!r})\n")
                for _ in range(MAX_ROUNDS):
                    self.verdict(FAIL)
                self.assertIsNone(self.stop())
                self.type_prompt(prompt)
                self.write("app.py", f"print('search', {prompt!r})\n")
                self.assertIn("kulmine:verifier", self.stop()["reason"])
                self.verdict(PASS)
                self.assertIsNone(self.stop())

    def test_every_failed_verdict_stays_on_record_while_the_rounds_start_over(self):
        for n_of_change in range(2):
            self.write("app.py", f"print({n_of_change})\n")
            self.verdict(FAIL)
            self.assertIn(f"round 1 of {MAX_ROUNDS}", self.stop()["reason"])
            self.verdict(PASS)
        self.type_prompt("Add a server")
        state = json.loads((Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify" / "s1.json").read_text())
        self.assertEqual([failure["report"] for failure in state["failures"]], [FAIL, FAIL])
        self.assertTrue(all(failure["at"] for failure in state["failures"]))

    def test_report_without_verdict_is_sent_back(self):
        self.write("app.py", "print('v2')\n")
        self.assertEqual(self.verdict("Looks fine.")["decision"], "block")
        self.assertIsNotNone(self.stop())

    def test_a_verifier_without_verdict_is_sent_back_at_most_twice(self):
        self.write("app.py", "print('v2')\n")
        hook_outputs = [self.verdict("Looks fine.") for _ in range(4)]
        self.assertEqual(sum(1 for hook_output in hook_outputs if hook_output), 2)

    def test_a_project_without_a_verify_skill_goes_straight_to_the_verifier(self):
        self.write("app.py", "print('v2')\n")
        reason = self.stop()["reason"]
        self.assertIn("kulmine:verifier", reason)
        self.assertNotIn("SKILL.md", reason)

    def test_paused_turn_ends_and_a_closing_question_does_not(self):
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.stop(background_tasks=[{"id": "1", "type": "subagent", "agent_type": "kulmine:verifier"}]))
        self.assertIsNotNone(self.run_hook("Stop", last_assistant_message="Which store should the export use?"))

    def test_the_report_of_a_background_verifier_keeps_the_turn_open(self):
        self.type_prompt("Make the export button work")
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.stop(background_tasks=[{"id": "1", "type": "subagent"}]))
        self.verdict(FAIL)
        for prompt in ("<task-notification>\n<status>completed</status>\n</task-notification>",
                       "Another Claude session sent a message:\n<agent-message from=\"a1\">Report</agent-message>"):
            self.run_hook("UserPromptSubmit", prompt=prompt, prompt_id=f"id of {prompt[:9]}")
            self.assertIn("export button does nothing", self.stop()["reason"])

    def test_code_waiting_for_a_report_is_verified_after_the_questions_in_between(self):
        agents = [{"id": "1", "type": "subagent"}]
        self.type_prompt("Make the export button work")
        self.write("app.py", "print('v2')\n")
        self.assertIsNone(self.stop(background_tasks=agents))
        self.type_prompt("How long will it take?")
        self.assertIsNone(self.stop(background_tasks=agents))
        self.run_hook("UserPromptSubmit", prompt="<task-notification>\n</task-notification>", prompt_id="n1")
        self.assertIn("app.py", self.stop()["reason"])

    def test_a_command_left_running_delays_the_verifier_to_the_next_prompt(self):
        server = [{"id": "1", "type": "shell", "status": "running", "command": "npm run dev"}]
        self.type_prompt("Make the export button work")
        self.assertIsNone(self.stop(background_tasks=server))
        for n_of_prompt, prompt in enumerate(("In CSV, please", "With the dates")):
            self.type_prompt(prompt)
            self.write("app.py", f"print({n_of_prompt})\n")
            self.assertIn("app.py", self.stop(background_tasks=server)["reason"])
        self.type_prompt("On two ports")
        self.write("app.py", "print('v2')\n")
        server.append({**server[0], "id": "2"})
        self.assertIn("has not verified", self.stop(background_tasks=server)["systemMessage"])
        self.type_prompt("How do I open it?")
        self.assertIn("app.py", self.stop(background_tasks=server)["reason"])

    def test_a_message_queued_while_the_agent_works_keeps_the_turn_open(self):
        self.type_prompt("Make the export button work")
        self.write("app.py", "print('v2')\n")
        self.run_hook("UserPromptSubmit", prompt="In CSV, please", prompt_id=f"p{self.n_of_prompts}")
        self.assertIn("app.py", self.stop()["reason"])

    def test_silent_while_the_session_has_turned_verification_off(self):
        self.write("app.py", "print('v2')\n")
        switch = Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify" / "off" / "s1"
        switch.parent.mkdir(parents=True)
        switch.write_text("")
        self.assertIsNone(self.stop())
        switch.unlink()
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_silent_where_the_project_or_the_environment_turned_it_off(self):
        self.write("app.py", "print('v2')\n")
        self.choose("off")
        self.assertIsNone(self.stop())
        self.choose("auto")
        self.assertIsNotNone(self.stop())
        self.env["KULMINE_VERIFY"] = "off"
        self.assertIsNone(self.stop())

    def test_silent_outside_a_plugin_install(self):
        self.write("app.py", "print('v2')\n")
        del self.env["CLAUDE_PLUGIN_ROOT"]
        self.assertIsNone(self.stop())


class UserRequests(Session):
    def context(self):
        hook_output = self.run_hook("SubagentStart", agent_type="kulmine:verifier")
        return hook_output["hookSpecificOutput"]["additionalContext"]

    def test_the_verifier_gets_the_users_request(self):
        self.assertIn("> Make the export button work", self.context())
        self.assertIsNone(self.run_hook("SubagentStart", agent_type="Explore"))

    def test_words_beside_the_apps_own_text_count(self):
        self.type_prompt("<system-reminder>The user opened app.py</system-reminder>\nExport it as CSV")
        self.type_prompt("<pasted_content id=\"1\">\nTypeError: no store\n</pasted_content id=\"1\">\nFix this error")
        self.log({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Keep the old button too"}})
        context = self.context()
        for words in ("> Export it as CSV", "> TypeError: no store", "> Fix this error", "> Keep the old button too"):
            self.assertIn(words, context)
        self.assertNotIn("The user opened", context)

    def test_a_long_request_reaches_the_verifier_with_its_two_ends(self):
        self.type_prompt("Import these prices\n" + "apple 1.20\n" * 1000 + "and leave the apples out")
        verifier_context = self.context()
        self.assertLess(len(verifier_context), 10_000)
        for words in ("> Import these prices", "> and leave the apples out"):
            self.assertIn(words, verifier_context)

    def test_a_command_counts_only_for_the_words_after_it(self):
        self.type_prompt("<command-message>shop:sketch</command-message>\n<command-name>/shop:sketch</command-name>\n"
                         "<command-args>three rough carts</command-args>")
        for words in ("<command-name>/compact</command-name>\n<command-args></command-args>",
                      "<bash-input>ls</bash-input>", "[Request interrupted by user]"):
            self.log({"type": "user", "message": {"role": "user", "content": words}})
        context = self.context()
        self.assertIn("> /shop:sketch three rough carts", context)
        self.assertIn("> Make the export button work", context)
        for noise in ("compact", "bash-input", "interrupted"):
            self.assertNotIn(noise, context)

    def test_the_commands_claude_code_runs_itself_are_no_request(self):
        for name, words in (("model", "sonnet"), ("effort", "high"), ("rename", "shop")):
            self.log({"type": "user", "isMeta": True, "message": {"role": "user", "content":
                      "<local-command-caveat>The command below ran in Claude Code.</local-command-caveat>"}},
                     {"type": "user", "message": {"role": "user", "content":
                      f"<command-name>/{name}</command-name>\n<command-args>{words}</command-args>"}},
                     {"type": "system", "subtype": "local_command", "content": "<local-command-stdout>Done"})
        context = self.context()
        self.assertIn("> Make the export button work", context)
        self.assertNotIn("sonnet", context)

    def test_messages_queued_during_a_turn_come_with_the_request_that_opened_it(self):
        queued_words = ("As CSV", "With the prices", "And the dates", "In euros")
        self.log(*({"type": "attachment", "attachment": {"type": "queued_command", "prompt": words}}
                   for words in queued_words))
        context = self.context()
        for words in ("Make the export button work", *queued_words):
            self.assertIn(f"> {words}", context)
        for words in ("Add a cart", "Add a coupon", "Add a search field"):
            self.type_prompt(words)
        self.assertNotIn("export button", self.context())


class WhenNeeded(Session):
    """The choice "When needed": a model reads the code changed since the last verdict and may let it go unverified."""

    def change_a_font(self, size=13):
        self.write("style.css", f"h1 {{\n  font-size: {size}px;\n}}\n")

    def changed_lines(self):
        """The lines added and removed in the diff of the last question."""
        return [line for line in self.questions()[-1]["diff"].splitlines()
                if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]

    def test_a_skipped_change_ends_the_turn_with_the_reason(self):
        self.judge_says(is_skipped=True, reason="the change is\none font size.")
        self.change_a_font()
        self.assertEqual(self.stop(), {"systemMessage": "kulmine skipped the verifier: the change is one font size."})

    def test_a_long_reason_is_cut_at_a_whole_word(self):
        self.judge_says(is_skipped=True, reason="smaller title " * 20)
        self.change_a_font()
        reason = self.stop()["systemMessage"].partition(": ")[2]
        self.assertEqual(set(reason.rstrip(".").split()), {"smaller", "title"})
        self.assertLess(len(reason), 120)

    def test_the_judge_reads_the_users_words_and_the_change_of_this_turn(self):
        self.write("app.py", "print('a big change of an hour ago')\n")
        self.verdict(PASS)
        self.type_prompt("Make the title smaller")
        self.change_a_font()
        self.stop()
        question = self.questions()[0]
        self.assertEqual(question["user_messages"], ["Make the export button work", "Make the title smaller"])
        self.assertIn("+  font-size: 13px;", question["diff"])
        self.assertNotIn("an hour ago", question["diff"])
        self.assertTrue(question["is_diff_whole"])
        self.assertEqual(question["other_files"], [])

    def test_a_file_changed_before_the_turn_shows_the_lines_of_the_turn(self):
        for is_committed in (False, True):
            with self.subTest(is_committed=is_committed):
                lines = [f"print({n_of_line}, {is_committed})" for n_of_line in range(20)]
                self.write("app.py", "\n".join(lines))
                if is_committed:
                    git(self.repo, "commit", "-q", "-am", "change")
                self.verdict(PASS)
                self.type_prompt("Greet the user first")
                self.write("app.py", "\n".join(["print('hello')", *lines]))
                self.stop()
                self.assertEqual(self.changed_lines(), ["+print('hello')"])

    def test_code_an_interrupted_turn_left_is_judged_with_the_next_change(self):
        self.type_prompt("Give 10% off the cart")
        self.write("app.py", "print('10% off')\n")
        self.type_prompt("Make the title smaller")
        self.change_a_font()
        self.stop()
        self.assertEqual(self.changed_lines(),
                         ["-print('v1')", "+print('10% off')", "+h1 {", "+  font-size: 13px;", "+}"])

    def test_what_changed_while_the_session_was_idle_is_left_out(self):
        self.type_prompt("What does the hook do?")
        self.assertIsNone(self.stop())
        (self.repo / "app.py").write_text("print('a commit of another session')\n")
        git(self.repo, "commit", "-q", "-am", "change")
        self.type_prompt("Make the title smaller")
        self.change_a_font()
        self.stop()
        self.assertEqual(self.changed_lines(), ["+h1 {", "+  font-size: 13px;", "+}"])

    def test_a_small_change_is_settled_and_rough_work_waits_for_the_verifier(self):
        for is_small in (True, False):
            with self.subTest(is_small=is_small):
                self.judge_says(is_skipped=True, reason="you asked for a sketch", is_small=is_small)
                self.type_prompt("Sketch a cart")
                self.write("cart.py", f"print('sketch', {is_small})\n")
                self.assertIn("systemMessage", self.stop())
                self.judge_says(is_skipped=False)
                self.type_prompt("I like it, ship it")
                self.write("app.py", f"print('shop', {is_small})\n")
                self.assertIn("kulmine:verifier", self.stop()["reason"])
                self.assertEqual(f"+print('sketch', {is_small})" in self.changed_lines(), not is_small)
                self.verdict(PASS)

    def test_a_change_made_after_the_pass_is_judged_alone(self):
        self.write("app.py", "print('v2')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.verdict(PASS)
        self.judge_says(is_skipped=True, reason="the change is one font size", is_small=True)
        self.change_a_font()
        self.assertIn("systemMessage", self.stop())
        self.assertEqual(self.changed_lines(), ["+h1 {", "+  font-size: 13px;", "+}"])

    def test_a_deleted_or_renamed_file_shows_its_lines(self):
        git(self.repo, "mv", "README.md", "guide.py")
        (self.repo / "app.py").unlink()
        self.log({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "r", "name": "Bash",
             "input": {"command": "git mv README.md guide.py; rm app.py"}}]}})
        self.stop()
        self.assertEqual(self.changed_lines(), ["-print('v1')", "+docs"])
        self.assertEqual(self.questions()[0]["other_files"], ["README.md"])

    def test_a_change_too_long_to_show_is_never_small(self):
        self.judge_says(is_skipped=True, reason="the change is one word", is_small=True)
        self.write("app.py", "print('v2')\n" * MAX_DIFF_CHARS)
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        question = self.questions()[0]
        self.assertEqual((len(question["diff"]), question["is_diff_whole"]), (MAX_DIFF_CHARS, False))

    def test_a_huge_change_is_read_no_further_than_it_is_shown(self):
        base, paths = snapshot(self.repo), [f"module{n_of_file}.py" for n_of_file in range(300)]
        for path in paths:
            (self.repo / path).write_text("print('hello')\n" * 100)
        with mock.patch.object(code_snapshot, "git", wraps=code_snapshot.git) as git_calls:
            self.assertFalse(diff_since(self.repo, base, paths)[1])
        self.assertLess(git_calls.call_count, 20)

    def test_files_too_large_to_keep_together_are_named(self):
        text = ("€" * 99 + "\n") * (MAX_KEPT_BYTES // 500)
        for name in ("a.py", "b.py"):
            self.write(name, text)
        self.verdict(PASS)
        self.type_prompt("Greet the user")
        for name in ("a.py", "b.py"):
            self.write(name, text + "print('hello')\n")
        self.stop()
        question = self.questions()[0]
        self.assertEqual(self.changed_lines(), ["+print('hello')"])
        self.assertIn("b.py: lines not shown", question["diff"])
        self.assertFalse(question["is_diff_whole"])

    def test_every_other_change_since_the_pass_reaches_the_judge(self):
        """Also the ones no call of the session names: a script, a subagent or another session made them."""
        (self.repo / ".gitignore").write_text("*.local.json\n")
        self.write("old.yaml", "currency: USD\n")
        self.verdict(PASS)
        self.type_prompt("Make the title smaller")
        self.change_a_font()
        other_files = [".github/deploy.yml", "docs/fonts.md", "prices.local.json", "vendor/pay.js"]
        for path in other_files:
            self.write(path, "new\n")
        for path in ("app.py", "prices.yaml"):
            (self.repo / path).write_text("written = 'by a script'\n")
        self.stop()
        self.assertCountEqual(self.questions()[0]["other_files"], [*other_files, "prices.yaml"])
        self.assertIn("+written = 'by a script'", self.changed_lines())

    def test_a_list_of_files_too_long_to_show_is_marked(self):
        self.change_a_font()
        for n_of_file in range(MAX_OTHER_FILES + 1):
            self.write(f"prices/{n_of_file}.json", "{}\n")
        self.stop()
        question = self.questions()[0]
        self.assertEqual((len(question["other_files"]), question["is_diff_whole"]), (MAX_OTHER_FILES, False))

    def test_a_long_message_keeps_both_ends(self):
        self.type_prompt("Sketch a cart. " + "It holds products. " * 200 + "Throw it away after.")
        self.change_a_font()
        self.stop()
        message = self.questions()[0]["user_messages"][-1]
        self.assertTrue(message.startswith("Sketch a cart.") and message.endswith("Throw it away after."))
        self.assertLess(len(message), 700)

    def test_the_judge_reads_as_many_messages_as_fit(self):
        wish = "Sketch a cart, I will throw it away"
        self.type_prompt(wish)
        for n_of_message in range(11):
            self.type_prompt(f"Move the button by {n_of_message} pixels")
        self.change_a_font()
        self.stop()
        self.assertIn(wish, self.questions()[-1]["user_messages"])
        for n_of_message in range(20):
            self.type_prompt(f"Move the button by {n_of_message} pixels. " * 20)
        self.change_a_font(size=14)
        self.stop()
        messages = self.questions()[-1]["user_messages"]
        self.assertTrue(messages[-1].startswith("Move the button by 19 pixels."))
        self.assertLessEqual(sum(map(len, messages)), MAX_MESSAGES_CHARS)

    def test_no_verdict_means_the_verifier_runs(self):
        self.change_a_font()
        no_verdicts = ["", "not JSON", json.dumps({"is_error": True, "result": "Not logged in"}),
                       json.dumps({"is_error": False, "structured_output": {"ok": True}}),
                       json.dumps({"is_error": False, "structured_output": {"ok": True, "reason": " "}})]
        for n_of_answer, answer in enumerate(no_verdicts):
            with self.subTest(answer=answer):
                self.type_prompt("Make the title smaller")
                self.change_a_font(size=20 + n_of_answer)
                self.env["FAKE_ANSWER"] = answer
                self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.type_prompt("Make the title smaller")
        self.change_a_font(size=40)
        self.env["KULMINE_JUDGE_COMMAND"] = str(self.repo / "no-such-command")
        self.assertIn("kulmine:verifier", self.stop()["reason"])

    def test_always_verifies_without_asking(self):
        self.choose("always")
        self.judge_says(is_skipped=True, reason="the change is one font size")
        self.change_a_font()
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.assertEqual(self.questions(), [])

    def test_the_answer_holds_while_the_code_stays_the_same(self):
        self.judge_says(is_skipped=True, reason="the change is one font size")
        self.change_a_font()
        first_output = self.stop()
        self.judge_says(is_skipped=False)
        self.assertEqual(self.stop(), first_output)
        self.assertEqual(len(self.questions()), 1)
        self.write("app.py", "print('v2')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.assertEqual(len(self.questions()), 2)

    def test_a_turn_that_needs_the_verifier_needs_it_to_the_end(self):
        self.write("app.py", "print('v2')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.judge_says(is_skipped=True, reason="the change is one word")
        self.write("app.py", "print('v3')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.assertEqual(len(self.questions()), 1)
        self.type_prompt("Fix the typo")
        self.write("app.py", "print('v4')\n")
        self.assertIn("systemMessage", self.stop())

    def test_the_fix_of_a_defect_is_verified_without_asking(self):
        self.judge_says(is_skipped=True, reason="the change is one word")
        self.write("app.py", "print('v2')\n")
        self.verdict(FAIL)
        self.write("app.py", "print('v3')\n")
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.assertEqual(self.questions(), [])


class Row(Session):
    """The verification the row above the prompt shows (`toggle_verification.tsx`), as `row/row_state.py` prints it."""

    def row(self):
        self.env["CLAUDE_CODE_SESSION_ID"] = "s1"
        return self.run_script("row/row_state.py")["verification"]

    def test_the_row_gets_the_projects_choice_the_skill_and_the_switch(self):
        self.assertEqual(self.row(), {"choice": "auto", "hasSkill": False, "isSwitchedOff": False})
        self.choose("always")
        self.write(".claude/skills/verify/SKILL.md", "Start with `python3 app.py`.\n")
        switch = Path(self.env["CLAUDE_PLUGIN_DATA"]) / "verify" / "off" / "s1"
        switch.parent.mkdir(parents=True)
        switch.write_text("")
        self.assertEqual(self.row(), {"choice": "always", "hasSkill": True, "isSwitchedOff": True})

    def test_the_skill_counts_wherever_claude_code_loads_it_from(self):
        checkout = self.repo
        self.write("apps/shop/cart/app.py", "print('cart')\n")
        self.write("apps/shop/.claude/skills/verify/SKILL.md", "Start with `npm run dev`.\n")
        self.assertFalse(self.row()["hasSkill"])
        self.repo = checkout / "apps" / "shop" / "cart"
        self.assertTrue(self.row()["hasSkill"])
        self.repo = checkout
        self.write(".claude/skills/verify/SKILL.md", "Start with `python3 app.py`.\n")
        self.repo = self.add_worktree()
        self.assertTrue(self.row()["hasSkill"])

    def test_the_row_has_no_verification_while_the_verifier_is_off(self):
        self.choose("off")
        self.assertIsNone(self.row())
        self.choose("auto")
        self.env["KULMINE_VERIFY"] = "off"
        self.assertIsNone(self.row())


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
            self.assertTrue(is_writing_tool({}, {"name": f"mcp__linear-acme__{tool_name}"}), tool_name)
        for tool_name in ("get_issue", "RetrieveEntities", "SearchEntities", "ListIssues"):
            self.assertFalse(is_writing_tool({}, {"name": f"mcp__linear-acme__{tool_name}"}), tool_name)


if __name__ == "__main__":
    unittest.main()
