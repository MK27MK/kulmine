#!/usr/bin/env python3
"""The call to `claude -p`: its time limit, and the notice that the model checks are off while nobody is signed in.
Run with `python3 -I -m unittest discover -s hooks/judge`."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import call_judge  # noqa: E402

DAY_SECONDS = 24 * 60 * 60
VERDICT = {"is_error": False, "structured_output": {"ok": True}}
# The answers of `claude -p --output-format json`, which exits 1 for each of them.
EXPIRED = {"is_error": True, "api_error_status": None, "terminal_reason": "api_error",
           "result": "Failed to authenticate: this login reached its time limit and cannot be renewed. Run "
                     "`claude auth login` to sign in again."}
REVOKED = {**EXPIRED, "api_error_status": 401,
           "result": "Failed to authenticate. API Error: 401 OAuth access token has expired."}
NEVER_SIGNED_IN = {**EXPIRED, "result": "Not logged in · Please run /login"}
WRONG_API_KEY = {**EXPIRED, "api_error_status": 401, "result": "Invalid API key · Fix external API key"}
OVERLOADED = {**EXPIRED, "api_error_status": 529, "result": "API Error: 529 Overloaded."}

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_DELAY_SECONDS", 0)))
answer = os.environ["FAKE_ANSWER"]
print(answer)
sys.exit(1 if json.loads(answer)["is_error"] else 0)
"""


class CallJudge(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plugin_data = Path(folder.name) / "data"
        claude = Path(folder.name) / "claude.py"
        claude.write_text(FAKE_CLAUDE)
        claude.chmod(claude.stat().st_mode | stat.S_IEXEC)
        environment = mock.patch.dict(os.environ, {"KULMINE_JUDGE_COMMAND": str(claude), "HOME": folder.name,
                                                   "CLAUDE_PLUGIN_DATA": str(self.plugin_data)})
        environment.start()
        self.addCleanup(environment.stop)

    def ask(self, answer: dict) -> dict | None:
        os.environ["FAKE_ANSWER"] = json.dumps(answer)
        return call_judge.ask_judge("Judge this.")

    def let_a_day_pass(self) -> None:
        for file in self.plugin_data.rglob("*"):
            if file.is_file():
                os.utime(file, (time.time() - DAY_SECONDS - 60,) * 2)

    def test_the_user_is_told_once_a_day_while_signed_out(self) -> None:
        for answer in (EXPIRED, REVOKED, NEVER_SIGNED_IN):
            with self.subTest(answer["result"]):
                self.assertIsNone(self.ask(answer))
                self.assertIn("claude auth login", call_judge.signed_out_notice() or "")
                self.assertIsNone(self.ask(answer))
                self.assertIsNone(call_judge.signed_out_notice())
                self.let_a_day_pass()

    def test_a_verdict_clears_the_notice(self) -> None:
        self.ask(EXPIRED)
        self.assertEqual(self.ask(VERDICT), {"ok": True})
        self.assertIsNone(call_judge.signed_out_notice())

    def test_a_day_without_calls_says_nothing(self) -> None:
        self.ask(EXPIRED)
        call_judge.signed_out_notice()
        self.ask(EXPIRED)
        self.let_a_day_pass()
        self.assertIsNone(call_judge.signed_out_notice())

    def test_other_failures_stay_silent(self) -> None:
        for answer in (WRONG_API_KEY, OVERLOADED):
            self.assertIsNone(self.ask(answer))
            self.assertIsNone(call_judge.signed_out_notice(), answer["result"])

    def test_a_folder_that_cannot_be_written_keeps_the_judge_working(self) -> None:
        self.plugin_data.write_text("a file where the folder should be")
        self.assertIsNone(self.ask(EXPIRED))
        self.assertIsNone(call_judge.signed_out_notice())
        self.assertEqual(self.ask(VERDICT), {"ok": True})

    def test_a_slow_judge_is_given_up_after_the_callers_limit(self) -> None:
        os.environ["FAKE_ANSWER"] = json.dumps(VERDICT)
        self.assertEqual(call_judge.ask_judge("Judge this.", timeout_seconds=30), {"ok": True})
        os.environ["FAKE_DELAY_SECONDS"] = "30"
        started_at = time.time()
        self.assertIsNone(call_judge.ask_judge("Judge this.", timeout_seconds=0.5))
        self.assertLess(time.time() - started_at, 10)


if __name__ == "__main__":
    unittest.main()
