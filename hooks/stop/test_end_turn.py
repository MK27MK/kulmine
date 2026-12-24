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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from end_turn import MAX_BLOCKS, MAX_MESSAGE_BLOCKS  # noqa: E402

HOOKS = Path(__file__).resolve().parents[1]
SCRIPT = HOOKS / "stop" / "end_turn.py"
RUN_HOOK = HOOKS / "run_hook.py"

# A stand-in for `claude -p`: logs each prompt and answers by `FAKE_JUDGE` (fail, pass, fix, broken). "fix" fails the
# first judgment and passes every recheck.
FAKE_JUDGE = """#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
with open(os.environ["FAKE_JUDGE_LOG"], "a") as log:
    log.write(json.dumps(prompt) + "\\n")
mode = os.environ["FAKE_JUDGE"]
if mode == "broken":
    sys.exit(1)
is_ok = mode == "pass" or (mode == "fix" and "<findings>" in prompt)
verdict = {"ok": True} if is_ok else {"ok": False, "reason": "kulmine: rewrite your last chat message: drop the offer."}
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

    def stop(self, message="It keeps the last answer for an hour.", is_active=True):
        event = {"session_id": "s1", "hook_event_name": "Stop", "cwd": str(self.cwd),
                 "transcript_path": str(self.transcript), "stop_hook_active": is_active,
                 "last_assistant_message": message}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True, env=self.env, cwd=self.cwd)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def judge_prompts(self):
        if not self.judge_log.exists():
            return []
        return [json.loads(line) for line in self.judge_log.read_text().splitlines()]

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
        self.assertIn("systemMessage", outputs[MAX_MESSAGE_BLOCKS])
        logged = (self.cwd / ".kulmine" / "stop-unresolved.jsonl").read_text().splitlines()
        self.assertIn("drop the offer", json.loads(logged[0])["problems"][0])
        self.assertEqual(len(self.judge_prompts()), MAX_MESSAGE_BLOCKS + 1)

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

    def work_in_a_repository(self):
        """Move the session into a repository with one commit."""
        self.git("init", "-q", "shop")
        self.cwd = self.cwd / "shop"
        self.git("commit", "-q", "--allow-empty", "-m", "Start")

    def git(self, *arguments):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *arguments], check=True, cwd=self.cwd)

    def record(self, content):
        with self.transcript.open("a") as transcript:
            transcript.write(json.dumps({"type": "assistant", "cwd": str(self.cwd), "message": {"content": [content]},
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
        self.env["CLAUDE_PLUGIN_ROOT"] = str(HOOKS.parent)
        subprocess.run([sys.executable, str(HOOKS / "verify" / "require_verification.py")], check=True, env=self.env,
                       input=json.dumps({"session_id": "s1", "hook_event_name": "SessionStart", "cwd": str(self.cwd)}),
                       text=True)
        self.write("cart.py")
        for n_of_attempt in range(MAX_BLOCKS):
            self.assertIn("verifier", self.stop(is_active=n_of_attempt > 0)["reason"])
        self.assertIn("uncommitted", self.stop()["reason"])
        self.assertIn("systemMessage", self.stop())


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
