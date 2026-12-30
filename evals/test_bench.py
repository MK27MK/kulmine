"""Tests of bench.py that start no model."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402


def write(folder, name, text):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TemporaryFolder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve()


class CaseTest(TemporaryFolder):
    def test_reads_the_folders_with_a_prompt(self):
        write(self.folder, "b-case/prompt.md", "Fix it\n")
        write(self.folder, "a-case/prompt.md", "Add it\n")
        write(self.folder, "a-case/followup.md", "And this\n")
        write(self.folder, "shared/helpers.py", "")
        cases = bench.Case.in_folder(self.folder)
        self.assertEqual([case.name for case in cases], ["a-case", "b-case"])
        self.assertEqual(cases[0].messages, ["Add it", "And this"])
        self.assertEqual(cases[1].messages, ["Fix it"])
        self.assertEqual(cases[1].text("rubric.md"), "")

    def test_every_case_of_the_repository_is_complete(self):
        for group in ("work", "heldout"):
            cases = bench.Case.in_folder(Path(__file__).resolve().parent / "cases" / group)
            self.assertTrue(cases)
            for case in cases:
                for name in ("case.md", "setup.sh", "check.py"):
                    self.assertTrue(case.text(name), f"{group}: a case lacks {name}")
                self.assertTrue(list((case.folder / "proof").glob("*.sh")), f"{group}: a case lacks a proof")


class CheckContractTest(TemporaryFolder):
    def checks(self, script):
        write(self.folder, "case/check.py", script)
        project = write(self.folder, "run/project/file.txt", "").parent
        write(self.folder, "record/transcript.jsonl", json.dumps({"type": "result", "result": "Done."}) + "\n")
        write(self.folder, "record/reply.md", "Done.")
        record = {"folder": self.folder / "record", "project": str(project), "base_commit": "abc",
                  "case_folder": str(self.folder / "case")}
        return bench.checks_of(record)

    def test_the_check_gets_the_project_and_the_run(self):
        script = ("import json, sys\nfrom pathlib import Path\nrun = json.load(open(sys.argv[2]))\n"
                  "print(json.dumps({'core_project': Path(sys.argv[1], 'file.txt').exists(),\n"
                  "                  'core_reply': run['final_reply'] == 'Done.' and run['replies'] == ['Done.'],\n"
                  "                  'pref_base': run['base_commit'] == 'abc'}))\n")
        self.assertEqual(self.checks(script), {"core_project": True, "core_reply": True, "pref_base": True})

    def test_the_check_runs_without_the_tokens_of_the_user(self):
        script = ("import json, os\nprint(json.dumps({'core_clean': not {'ANTHROPIC_API_KEY', 'GH_TOKEN',\n"
                  "    'CLAUDE_CODE_OAUTH_TOKEN'} & set(os.environ)}))\n")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "GH_TOKEN": "t", "CLAUDE_CODE_OAUTH_TOKEN": "o"}):
            self.assertEqual(self.checks(script), {"core_clean": True})

    def test_a_verdict_that_is_no_boolean_is_a_technical_failure(self):
        for script in ("print('{\"core_x\": 1}')", "print('{}')", "print('no json')", "raise SystemExit(1)"):
            with self.subTest(script=script), self.assertRaises(bench.TechnicalFailure):
                self.checks(script)


def record(case, arm, checks, cost_usd, repeat=1):
    return {"case": case, "arm": arm, "repeat": repeat, "checks": checks, "cost_usd": cost_usd, "turns": 4, "minutes": 2.0,
            "n_of_reply_characters": 300}


class ReportArithmeticTest(TemporaryFolder):
    RECORDS = [
        record("one", "base", {"core_a": True, "core_b": False, "pref_c": True}, 0.10),
        record("one", "base", {"core_a": True, "core_b": True, "pref_c": True}, 0.30, repeat=2),
        record("one", "new", {"core_a": True, "core_b": True, "pref_c": False}, 0.40),
        record("two", "base", {"core_a": True}, 0.20),
        record("two", "new", {"core_a": False}, 0.20),
    ]

    def test_means_of_the_repeats_then_differences_paired_by_case(self):
        means = bench.case_means(self.folder, self.RECORDS, "base")
        self.assertEqual(means["base", bench.SOLVED], {"one": 0.5, "two": 1.0})
        self.assertEqual(means["base", "Core checks"], {"one": 0.75, "two": 1.0})
        self.assertAlmostEqual(means["base", "Cost, USD"]["one"], 0.20)
        arm, measure, difference, _, n_of_cases, won, lost, tied = bench.difference_row("new", bench.SOLVED, means, "base")
        self.assertEqual((arm, difference, n_of_cases, won, lost, tied), ("new", "-25%", 2, 1, 1, 0))
        self.assertEqual(bench.difference_row("new", "Cost, USD", means, "base")[2], "+0.1000")
        self.assertEqual(bench.mean_of(means["base", "Preference checks"]), 1.0)

    def test_length_of_a_reply_leaves_out_its_commands(self):
        self.assertEqual(bench.reply_characters("Done.\n\n```bash\ngit merge new\n```\n"), len("Done."))

    def test_interval_of_equal_differences_and_of_one_case(self):
        self.assertEqual(bench.bootstrap_interval([0.5, 0.5, 0.5]), (0.5, 0.5))
        self.assertIsNone(bench.bootstrap_interval([0.5]))


class ArmTest(TemporaryFolder):
    def setUp(self):
        super().setUp()
        self.repository = self.folder / "repository"
        write(self.repository, ".claude-plugin/plugin.json", '{"name": "demo"}')
        write(self.repository, "rules/a.md", "first\n")
        write(self.repository, "evals/cases/answer.txt", "secret\n")
        for arguments in (["init", "-q"], ["add", "-A"], ["-c", "user.name=Dev", "-c", "user.email=dev@example.com",
                                                          "-c", "commit.gpgsign=false", "commit", "-qm", "first"]):
            subprocess.run(["git", "-C", str(self.repository), *arguments], check=True)
        write(self.repository, "rules/a.md", "not committed\n")

    def test_the_plugin_of_a_git_ref_has_its_files_and_no_evals(self):
        arm = bench.Arm.parse("main=ref:HEAD")
        self.assertEqual((arm.plugin, arm.git_ref), (None, "HEAD"))
        with mock.patch.object(bench, "REPOSITORY", self.repository):
            checked_out = arm.checked_out(self.folder / "out")
            self.assertEqual(arm.checked_out(self.folder / "out"), checked_out)
        self.assertEqual((checked_out.plugin / "rules/a.md").read_text(), "first\n")
        self.assertFalse((checked_out.plugin / "evals").exists())

    def test_an_unknown_ref_stops(self):
        with mock.patch.object(bench, "REPOSITORY", self.repository), self.assertRaises(SystemExit):
            bench.Arm.parse("x=ref:nowhere").checked_out(self.folder / "out")

    def test_the_copy_of_a_plugin_folder_has_no_evals(self):
        write(self.repository, "skills/x/evals/kept.md", "")
        bench.copy_plugin(self.repository, self.folder / "copy")
        self.assertFalse((self.folder / "copy/evals").exists())
        self.assertTrue((self.folder / "copy/skills/x/evals/kept.md").exists())
        self.assertFalse((self.folder / "copy/.git").exists())

    def test_an_arm_without_a_source_has_no_plugin(self):
        self.assertEqual(bench.Arm.parse("none"), bench.Arm("none", None))


if __name__ == "__main__":
    unittest.main()
