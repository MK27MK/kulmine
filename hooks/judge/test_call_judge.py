#!/usr/bin/env python3
"""The call to `claude -p`: its time limit, and the notice that the model checks are off while no call brings a verdict.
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
# Words of the notice by the `result` in the output of `claude -p --output-format json` at exit code 1.
WORDS_BY_FAILURE = {
    "Not logged in · Please run /login": "Run `claude auth login` in a terminal",
    "Failed to authenticate. API Error: 401 OAuth access token has expired.": "Run `claude auth login` in a terminal",
    "You've hit your session limit · resets 3:45pm": "off: You've hit your session limit · resets 3:45pm",
    "Credit balance is too low": "off: Credit balance is too low",
    "Invalid API key · Fix external API key": "off: Invalid API key · Fix external API key",
    "API Error: Can't reach the API server, check your internet or DNS (ENOTFOUND)": "off: Can't reach the API server",
    "There's an issue with the selected model (haiku). Run --model to pick a different model.": "`KULMINE_JUDGE_MODEL`",
    "": "gave no readable answer",
}

# A stand-in for `claude`, which waits longer before each retry of a failed request, ten times unless told otherwise.
FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_BACKOFF_SECONDS", 0)) * 2 ** int(os.environ.get("CLAUDE_CODE_MAX_RETRIES", 10)))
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

    def ask(self, answer: dict, **limits: float) -> dict | None:
        os.environ["FAKE_ANSWER"] = json.dumps(answer)
        return call_judge.ask_judge("Judge this.", **limits)

    def fail(self, words: str = "API Error: 529 Overloaded.", **limits: float) -> str:
        """The words the user reads after a call that fails with `words`."""
        self.assertIsNone(self.ask({"is_error": True, "result": words}, **limits))
        return call_judge.checks_off_notice() or ""

    def let_a_day_pass(self) -> None:
        for file in self.plugin_data.rglob("*"):
            if file.is_file():
                os.utime(file, (time.time() - DAY_SECONDS - 60,) * 2)

    def test_the_user_hears_every_cause_after_two_failed_calls_in_a_row(self) -> None:
        for failure, words in WORDS_BY_FAILURE.items():
            with self.subTest(failure):
                self.assertEqual(self.fail(failure), "")
                self.assertIn(words, self.fail(failure))
                self.assertEqual(self.ask(VERDICT), {"ok": True})
                self.let_a_day_pass()

    def test_the_user_hears_it_once_a_day(self) -> None:
        self.assertEqual([bool(self.fail()) for _ in range(4)], [False, True, False, False])
        self.let_a_day_pass()
        self.assertEqual([bool(self.fail()) for _ in range(2)], [True, False])

    def test_a_single_failed_call_stays_silent(self) -> None:
        for _ in range(3):
            self.assertEqual(self.fail(), "")
            self.assertEqual(self.ask(VERDICT), {"ok": True})
            self.assertIsNone(call_judge.checks_off_notice())

    def test_a_day_without_calls_says_nothing(self) -> None:
        for _ in range(3):
            self.fail()
        self.let_a_day_pass()
        self.assertIsNone(call_judge.checks_off_notice())

    def test_a_missing_claude_is_told_and_a_cloud_session_stays_silent(self) -> None:
        del os.environ["KULMINE_JUDGE_COMMAND"]
        os.environ["PATH"] = str(self.plugin_data)
        for remote, words in (("true", ""), ("", "the `claude` command is missing")):
            os.environ["CLAUDE_CODE_REMOTE"] = remote
            self.fail()
            self.assertIn(words, self.fail() or "nothing")
            self.assertEqual(self.plugin_data.exists(), bool(words))

    def test_a_folder_that_cannot_be_written_keeps_the_judge_working(self) -> None:
        self.plugin_data.write_text("a file where the folder should be")
        self.assertEqual([self.fail(), self.fail()], ["", ""])
        self.assertEqual(self.ask(VERDICT), {"ok": True})

    def test_a_slow_judge_is_given_up_after_the_callers_limit(self) -> None:
        self.assertEqual(self.ask(VERDICT, timeout_seconds=30), {"ok": True})
        os.environ["FAKE_BACKOFF_SECONDS"] = "30"
        started_at = time.time()
        self.assertEqual(self.fail(timeout_seconds=0.5), "")
        self.assertIn("took too long to answer", self.fail(timeout_seconds=0.5))
        self.assertLess(time.time() - started_at, 10)

    def test_a_call_without_a_network_ends_in_time_to_name_its_cause(self) -> None:
        os.environ["FAKE_BACKOFF_SECONDS"] = "0.02"  # 0.6 seconds after five retries, 20 after ten.
        for _ in range(2):
            notice = self.fail("API Error: Unable to connect to API", timeout_seconds=10)
        self.assertIn("Unable to connect to API", notice)


if __name__ == "__main__":
    unittest.main()
