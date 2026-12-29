"""The runner of the tests: it runs each test once, and skips a file that passed on the same content. Run with
`python3 run_tests.py test_run_tests.py`."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parent / "run_tests.py"
PRICES = """import unittest
from pathlib import Path


class Prices(unittest.TestCase):
    pass


def check(n_of_apples):
    def test(self):
        with Path(__file__).with_name("runs.log").open("a") as log:
            log.write(f"{n_of_apples}\\n")
        self.assertLess(n_of_apples, LIMIT)
    return test


LIMIT = 100
for n_of_apples in range(20):
    setattr(Prices, f"test_{n_of_apples}_apples", check(n_of_apples))
"""
# The runner counts the `def test_` of a file to choose its number of processes.
MANY_TESTS = "\n".join(f"    def test_{name}(self): pass" for name in "abcdefghijklmnopqrst")


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shop = Path(folder.name).resolve() / "shop"
        (self.shop / "prices").mkdir(parents=True)
        shutil.copy(RUNNER, self.shop)
        self.test_file = self.shop / "prices/test_prices.py"
        self.test_file.write_text(PRICES.replace("    pass", MANY_TESTS))
        (self.shop / ".gitignore").write_text("runs.log\n__pycache__\n")
        self.git("init", "-q")

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", "-C", str(self.shop), "-c", "user.name=Test", "-c", "user.email=test@example.com", *arguments],
                       check=True, capture_output=True)

    def run_tests(self, *arguments: str, folder: Path | None = None) -> subprocess.CompletedProcess[str]:
        folder = folder or self.shop
        return subprocess.run([sys.executable, "run_tests.py", *arguments], cwd=folder, capture_output=True, text=True)

    def test_the_processes_of_a_long_file_run_each_test_once(self) -> None:
        completed = self.run_tests()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        runs = (self.shop / "prices/runs.log").read_text().split()
        self.assertEqual(sorted(map(int, runs)), list(range(20)))
        self.assertIn("Ran 40 tests", completed.stdout)

    def test_a_file_that_passed_waits_for_a_change_of_the_content(self) -> None:
        self.run_tests()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Prices")
        self.git("worktree", "add", "-q", "../worktree")
        for folder in (self.shop, self.shop.parent / "worktree"):
            self.assertIn("Ran 0 tests", self.run_tests(folder=folder).stdout)
        self.assertIn("Ran 40 tests", self.run_tests("--again").stdout)
        (self.shop / "README.md").write_text("A shop.")
        self.assertIn("Ran 40 tests", self.run_tests().stdout)

    def test_a_failed_file_runs_again_and_shows_its_failure(self) -> None:
        self.test_file.write_text(self.test_file.read_text().replace("LIMIT = 100", "LIMIT = 19"))
        for _ in range(2):
            completed = self.run_tests("prices")
            self.assertEqual(completed.returncode, 1)
            self.assertIn("19 not less than 19", completed.stdout)
            self.assertIn("1 failed: prices/test_prices.py", completed.stdout)

    def test_a_file_with_a_test_that_skipped_itself_runs_again(self) -> None:
        self.test_file.write_text(self.test_file.read_text().replace(
            "def test_a(self): pass", "def test_a(self): self.skipTest('No server here')"))
        for _ in range(2):
            completed = self.run_tests()
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertIn("Ran 40 tests", completed.stdout)
            self.assertIn("1 skipped for what this computer lacks", completed.stdout)

    def test_a_file_that_does_not_load_fails(self) -> None:
        self.test_file.write_text("import no_such_module\n")
        self.assertIn("no_such_module", self.run_tests().stdout)


if __name__ == "__main__":
    unittest.main()
