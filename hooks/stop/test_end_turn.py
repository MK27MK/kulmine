#!/usr/bin/env python3
"""The turn's end: one Stop hook, a judge that only shrinks its findings, and limits under Claude Code's cap.
Run with `python3 -I -m unittest discover -s hooks/stop`."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
for folder in ("chat", "judge", "stop", "verify"):
    sys.path.insert(0, str(HOOKS / folder))
from call_judge import CHECKS_OFF_NOTICE, JUDGE_TIMEOUT_SECONDS, SIGNED_OUT  # noqa: E402
from end_turn import (CHECK_SCRIPTS, FINAL_MESSAGE_SCRIPT, MAX_BLOCKS, MAX_MESSAGE_BLOCKS,  # noqa: E402
                      SCRIPT_TIMEOUT_SECONDS, TIMEOUT_SECONDS_BY_SCRIPT, VERIFY_SCRIPT, VERIFY_TIMEOUT_NOTICE, script_answer)
from check_final_message import REQUEST_TIMEOUT_SECONDS  # noqa: E402
from code_snapshot import MAX_DIFF_SECONDS  # noqa: E402
from require_verification import SKIP_NOTICE, SKIP_TIMEOUT_SECONDS  # noqa: E402

SCRIPT = HOOKS / "stop" / "end_turn.py"
RUN_HOOK = HOOKS / "run_hook.py"

# A stand-in for `claude -p`: logs each prompt and judges the reply by `FAKE_JUDGE` (fail, pass, fix, broken, signed
# out). "fix" fails the first judgment and passes every recheck. `FAKE_SKIP` is its reason to skip the verifier, for a
# small change unless it says "rough".
FAKE_JUDGE = """#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
with open(os.environ["FAKE_JUDGE_LOG"], "a") as log:
    log.write(json.dumps(prompt) + "\\n")
mode, skip_reason = os.environ["FAKE_JUDGE"], os.environ.get("FAKE_SKIP", "")
if mode == "broken":
    sys.exit(1)
if mode == "signed out":
    print(json.dumps({"type": "result", "is_error": True, "result": "Not logged in \\u00b7 Please run /login"}))
    sys.exit(1)
is_ok = mode == "pass" or (mode == "fix" and "<findings>" in prompt)
verdict = {"ok": True} if is_ok else {"ok": False, "reason": "kulmine: rewrite your last chat message: drop the offer.",
                                      "fault": "the reply offers more work"}
if "ask for a text to read" in prompt:
    verdict = {"ok": False}
if "needs the verifier" in prompt:
    verdict = {"ok": bool(skip_reason), "reason": skip_reason, "is_small": "rough" not in skip_reason}
print(json.dumps({"type": "result", "is_error": False, "structured_output": verdict}))
"""


class EndTurn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        judge = base / "judge.py"
        judge.write_text(FAKE_JUDGE)
        judge.chmod(judge.stat().st_mode | stat.S_IEXEC)
        self.judge_log = base / "judge.log"
        self.data = base / "data"
        self.transcript = base / "transcript.jsonl"
        self.transcript.write_text("")
        self.type_prompt("What does the cache do?")
        self.env = {name: setting for name, setting in os.environ.items()
                    if name not in {"CLAUDE_PLUGIN_ROOT", "KULMINE_STYLE", "KULMINE_HOOKS"}}
        self.env.update({"KULMINE_JUDGE_COMMAND": str(judge), "FAKE_JUDGE_LOG": str(self.judge_log),
                         "FAKE_JUDGE": "pass", "CLAUDE_PLUGIN_DATA": str(self.data), "HOME": str(base)})
        self.cwd = base

    def tearDown(self):
        self.tmp.cleanup()

    def type_prompt(self, words):
        """Open a new turn with a message the user typed."""
        n_of_lines = len(self.transcript.read_text().splitlines())
        with self.transcript.open("a") as transcript:
            transcript.write(json.dumps({"type": "user", "uuid": f"u{n_of_lines}",
                                         "message": {"role": "user", "content": words}}) + "\n")

    def stop(self, message="It keeps the last answer for an hour.", is_active=True, **fields):
        event = {"session_id": "s1", "hook_event_name": "Stop", "cwd": str(self.cwd),
                 "transcript_path": str(self.transcript), "stop_hook_active": is_active,
                 "last_assistant_message": message, **fields}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True, env=self.env, cwd=self.cwd)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def judge_prompts(self):
        if not self.judge_log.exists():
            return []
        return [json.loads(line) for line in self.judge_log.read_text().splitlines()]

    def run_verify_script(self, event_name, **fields):
        event = {"session_id": "s1", "hook_event_name": event_name, "cwd": str(self.cwd), **fields}
        subprocess.run([sys.executable, str(RUN_HOOK), VERIFY_SCRIPT], input=json.dumps(event), text=True, check=True,
                       env=self.env, cwd=self.cwd)

    def git(self, *arguments):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *arguments], check=True, cwd=self.cwd)

    def work_in_a_repository(self):
        """Move the session into a repository with one commit."""
        self.git("init", "-q", "shop")
        self.cwd = self.cwd.resolve() / "shop"
        self.git("commit", "-q", "--allow-empty", "-m", "Start")

    def install_the_verifier(self):
        self.env["CLAUDE_PLUGIN_ROOT"] = str(HOOKS.parent)
        self.run_verify_script("SessionStart")

    def record(self, tool_use):
        with self.transcript.open("a") as transcript:
            transcript.write(json.dumps({"type": "assistant", "cwd": str(self.cwd), "message": {"content": [tool_use]},
                                         "timestamp": datetime.now(timezone.utc).isoformat()}) + "\n")

    def write(self, name):
        """Have the session write a file."""
        self.record({"type": "tool_use", "id": f"toolu_{name}", "name": "Write",
                     "input": {"file_path": str(self.cwd / name)}})
        (self.cwd / name).write_text("new\n")

    def commit(self, name):
        """Have the session commit a file."""
        self.record({"type": "tool_use", "id": f"toolu_commit_{name}", "name": "Bash",
                     "input": {"command": f"git add {name} && git commit -qm 'Add {name}'"}})
        self.git("add", name)
        self.git("commit", "-q", "-m", f"Add {name}")

    def change_code(self):
        """Have the session change code in a repository, with the verifier installed, and commit it."""
        self.work_in_a_repository()
        self.install_the_verifier()
        self.write("style.css")
        self.commit("style.css")

    def test_a_clean_message_ends_the_turn(self):
        self.assertIsNone(self.stop(is_active=False))

    def test_the_judge_rechecks_only_its_own_findings(self):
        self.env["FAKE_JUDGE"] = "fix"
        self.assertEqual(self.stop(is_active=False)["decision"], "block")
        self.assertIsNone(self.stop())
        first, recheck = self.judge_prompts()
        self.assertNotIn("<findings>", first)
        self.assertIn("drop the offer", recheck)
        self.assertIn("Raise nothing else", recheck)

    def test_the_judge_gets_the_users_request(self):
        self.stop(is_active=False)
        self.assertIn("What does the cache do?", self.judge_prompts()[0])

    def test_no_new_judgment_after_the_findings_are_fixed(self):
        self.env["FAKE_JUDGE"] = "fix"
        self.stop(is_active=False)
        self.stop()
        self.env["FAKE_JUDGE"] = "fail"
        self.assertIsNone(self.stop())
        self.assertEqual(len(self.judge_prompts()), 2)

    def test_a_broken_judge_lets_the_message_pass(self):
        self.env["FAKE_JUDGE"] = "broken"
        self.assertIsNone(self.stop(is_active=False))

    def test_a_missing_judge_lets_the_message_pass(self):
        self.env["KULMINE_JUDGE_COMMAND"] = str(self.cwd / "no-such-judge")
        self.assertIsNone(self.stop(is_active=False))

    def test_a_project_without_reply_checks_ends_the_turn_unjudged(self):
        self.env["FAKE_JUDGE"] = "fail"
        (self.cwd / ".kulmine").mkdir()
        (self.cwd / ".kulmine" / "config.json").write_text('{"settings": {"reply_checks": "off"}}')
        self.assertIsNone(self.stop("It keeps the answer \u2014 for an hour.", is_active=False))
        self.assertEqual(self.judge_prompts(), [])

    def test_code_checks_and_judge_go_back_in_one_block(self):
        self.env["FAKE_JUDGE"] = "fail"
        reason = self.stop("It keeps the answer \u2014 for an hour.", is_active=False)["reason"]
        self.assertIn("em dash", reason)
        self.assertIn("drop the offer", reason)

    def test_a_message_that_stays_wrong_ends_the_turn_after_the_limit(self):
        self.env["FAKE_JUDGE"] = "fail"
        outputs = [self.stop(is_active=n_of_attempt > 0) for n_of_attempt in range(10)]
        blocks = [hook_output for hook_output in outputs if hook_output and hook_output.get("decision") == "block"]
        self.assertEqual(len(blocks), MAX_MESSAGE_BLOCKS)
        self.assertIn("\n- the reply offers more work", outputs[MAX_MESSAGE_BLOCKS]["systemMessage"])
        logged = (self.cwd / ".kulmine" / "stop-unresolved.jsonl").read_text().splitlines()
        self.assertIn("drop the offer", json.loads(logged[0])["problems"][0])
        self.assertEqual(len(self.judge_prompts()), MAX_MESSAGE_BLOCKS + 1)

    def test_the_notice_names_each_open_problem_without_the_words_for_the_agent(self):
        self.change_code()
        for message, open_problem in (
                ("It keeps the answer \u2014 for an hour.", "the reply uses an em dash"),
                ("http://127.0.0.1:41000/pages/report/cache.html", "the reply links a page and lacks the sentence with the result")):
            self.type_prompt("And how long does it keep it?")
            notices = [self.stop(message, is_active=n_of_attempt > 0) for n_of_attempt in range(MAX_BLOCKS + 2)]
            listed = notices[-1]["systemMessage"].splitlines()[1:]
            self.assertTrue(any(line.startswith(f"- {open_problem}") for line in listed), listed)
            self.assertNotRegex("\n".join(listed), "kulmine:|Rewrite|your last")

    def test_blocks_never_reach_claude_codes_cap(self):
        self.env["FAKE_JUDGE"] = "fail"
        outputs = [self.stop("a \u2014 b", is_active=n_of_attempt > 0) for n_of_attempt in range(12)]
        n_of_blocks = sum(1 for hook_output in outputs if hook_output and hook_output.get("decision") == "block")
        self.assertLessEqual(n_of_blocks, min(MAX_BLOCKS, 8))

    def test_a_new_turn_starts_over(self):
        self.env["FAKE_JUDGE"] = "fail"
        for n_of_attempt in range(MAX_MESSAGE_BLOCKS + 1):
            self.stop(is_active=n_of_attempt > 0)
        self.type_prompt("And how long does it keep it?")
        self.assertEqual(self.stop(is_active=False)["decision"], "block")

    def test_a_background_task_notification_keeps_the_turn(self):
        self.env["FAKE_JUDGE"] = "fail"
        for _ in range(MAX_MESSAGE_BLOCKS):
            self.stop(is_active=False)
        with self.transcript.open("a") as transcript:
            for origin in ({"kind": "task-notification"}, None):
                transcript.write(json.dumps({"type": "user", "uuid": f"n{origin}", **({"origin": origin} if origin else {}),
                                             "message": {"role": "user",
                                                         "content": "<task-notification>\nDone?\n</task-notification>"}})
                                 + "\n")
        self.assertNotEqual((self.stop(is_active=False) or {}).get("decision"), "block")

    def test_the_limit_holds_when_tool_calls_reset_stop_hook_active(self):
        self.env["FAKE_JUDGE"] = "fail"
        outputs = [self.stop(is_active=False) for _ in range(6)]
        n_of_blocks = sum(1 for hook_output in outputs if hook_output and hook_output.get("decision") == "block")
        self.assertEqual(n_of_blocks, MAX_MESSAGE_BLOCKS)

    def test_the_reply_waits_for_the_verifier(self):
        self.change_code()
        self.assertIn("kulmine:verifier", self.stop(is_active=False)["reason"])
        self.assertEqual(len(self.judge_prompts()), 1)

    def test_a_skipped_verifier_is_told_once_after_the_rewrite(self):
        self.change_code()
        self.env.update(FAKE_JUDGE="fix", FAKE_SKIP="the change is one font size")
        self.assertEqual(set(self.stop(is_active=False)), {"decision", "reason"})
        self.assertEqual(self.stop(), {"systemMessage": SKIP_NOTICE.format(reason="the change is one font size")})
        self.assertIsNone(self.stop())

    def test_a_skipped_verifier_is_told_once_when_background_work_goes_on(self):
        self.change_code()
        self.env["FAKE_SKIP"] = "you asked for a rough sketch"
        self.assertIn("rough sketch", self.stop(is_active=False)["systemMessage"])
        for background_tasks in ([{"id": "b1", "type": "shell"}], []):
            self.assertIsNone(self.stop(background_tasks=background_tasks))

    def test_a_pause_goes_untold_once_the_verifier_has_run(self):
        self.change_code()
        self.env["FAKE_JUDGE"] = "fix"
        self.assertIn("drop the offer", self.stop(background_tasks=[{"id": "b1", "type": "shell"}])["reason"])
        self.assertIn("kulmine:verifier", self.stop()["reason"])
        self.run_verify_script("SubagentStop", agent_type="kulmine:verifier", last_assistant_message="Verdict: PASS")
        self.assertIsNone(self.stop())

    def test_the_user_is_told_when_the_verifier_script_runs_out_of_time(self):
        for script, answer in ((VERIFY_SCRIPT, {"systemMessage": VERIFY_TIMEOUT_NOTICE}), (FINAL_MESSAGE_SCRIPT, {})):
            with self.subTest(script=script):
                self.assertEqual(script_answer(script, "{}", timeout_seconds=0.001), answer)

    def test_a_turn_that_ends_with_open_problems_tells_the_skipped_verifier_too(self):
        self.change_code()
        self.env.update(FAKE_JUDGE="fail", FAKE_SKIP="the change is one font size")
        self.stop(is_active=False)
        notice = self.stop()["systemMessage"]
        self.assertIn("skipped the verifier", notice)
        self.assertIn("with these problems open", notice)

    def test_a_request_to_commit_waits_for_the_next_commit(self):
        self.work_in_a_repository()
        self.write("cart.py")
        self.assertIn("- `cart.py` on", self.stop(is_active=False)["reason"])
        self.write("tax.py")
        self.assertIsNone(self.stop())
        self.type_prompt("Thanks. Now the tip?")
        self.write("tip.py")
        self.assertIsNone(self.stop(is_active=False))
        self.commit("tax.py")
        self.assertIn("- `tip.py` on", self.stop()["reason"])
        self.commit("tip.py")
        self.assertIsNone(self.stop())

    def test_the_requests_to_commit_of_a_turn_have_a_limit(self):
        self.work_in_a_repository()
        n_of_requests = 0
        for n_of_file in range(MAX_BLOCKS + 1):
            self.write(f"{n_of_file}.py")
            n_of_requests += (self.stop(is_active=n_of_file > 0) or {}).get("decision") == "block"
            self.commit(f"{n_of_file}.py")
        self.assertEqual(n_of_requests, MAX_BLOCKS)

    def test_the_verifier_comes_before_the_commit_and_its_requests_leave_room_for_one(self):
        self.work_in_a_repository()
        self.install_the_verifier()
        self.write("cart.py")
        for n_of_attempt in range(MAX_BLOCKS):
            self.assertIn("verifier", self.stop(is_active=n_of_attempt > 0)["reason"])
        self.assertIn("uncommitted", self.stop()["reason"])
        self.assertIn("systemMessage", self.stop())

    def test_the_second_failed_judge_in_a_row_is_told_once(self):
        self.env["FAKE_JUDGE"] = "signed out"
        notice = {"systemMessage": CHECKS_OFF_NOTICE.format(cause=SIGNED_OUT)}
        for expected_output in (None, notice, None):
            self.type_prompt("And how long does it keep it?")
            self.assertEqual(self.stop(is_active=False), expected_output)

    def test_the_longest_run_fits_in_the_time_of_the_hook(self):
        [[entry]] = [group["hooks"] for group in json.loads((HOOKS / "hooks.json").read_text())["hooks"]["Stop"]]
        longest_run_seconds = JUDGE_TIMEOUT_SECONDS + sum(
            TIMEOUT_SECONDS_BY_SCRIPT.get(script, SCRIPT_TIMEOUT_SECONDS) for script in CHECK_SCRIPTS)
        self.assertLess(longest_run_seconds, entry["timeout"])
        self.assertLess(MAX_DIFF_SECONDS + SKIP_TIMEOUT_SECONDS, TIMEOUT_SECONDS_BY_SCRIPT[VERIFY_SCRIPT])
        self.assertLess(REQUEST_TIMEOUT_SECONDS, TIMEOUT_SECONDS_BY_SCRIPT[FINAL_MESSAGE_SCRIPT])


class RunHook(unittest.TestCase):
    def run_script(self, script, env=None):
        return subprocess.run([sys.executable, str(RUN_HOOK), script], input="{}", capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def test_a_missing_script_lets_the_session_go_on(self):
        completed = self.run_script("no/such_script.py")
        self.assertEqual(completed.returncode, 0)
        self.assertIn("missing", completed.stderr)

    def test_a_script_keeps_its_exit_code_and_output(self):
        with tempfile.TemporaryDirectory(dir=HOOKS) as folder:
            script = Path(folder) / "blocks.py"
            script.write_text("import sys\nprint('out')\nsys.exit(2)\n")
            completed = self.run_script(str(script.relative_to(HOOKS)))
        self.assertEqual((completed.returncode, completed.stdout), (2, "out\n"))

    def test_a_crash_does_not_block(self):
        with tempfile.TemporaryDirectory(dir=HOOKS) as folder:
            script = Path(folder) / "crashes.py"
            script.write_text("raise RuntimeError('boom')\n")
            completed = self.run_script(str(script.relative_to(HOOKS)))
        self.assertEqual(completed.returncode, 1)

    def test_off_switch(self):
        self.assertEqual(self.run_script("stop/end_turn.py", {"KULMINE_HOOKS": "off"}).returncode, 0)


if __name__ == "__main__":
    unittest.main()
