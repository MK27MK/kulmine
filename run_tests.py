#!/usr/bin/env python3
"""Run kulmine's Python tests: `python3 run_tests.py`, or with the files and folders to test after it.

The tests were the longest wait of a session, for two reasons:

- One file took longer than all the others together, so a run could pass the ten minutes Claude Code gives a command.
  Here several processes share the tests of a long file.
- Each agent ran again the tests that had passed for the agent before it. Here a run skips each file that passed on the
  same content of the checkout, in any worktree of the repository: after a commit, or a merge that adds nothing, it
  runs no test. `--again` runs the skipped files too. A file with a test that skipped itself runs again each time: a
  test the sandbox lacks a server for has to run outside it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
N_OF_TESTS_PER_PROCESS = 8
TIMEOUT_SECONDS = 300
MAX_REMEMBERED_CONTENTS = 50
# The user approves texts while the agents work, and no test reads the approvals of kulmine itself.
UNTESTED_FILES = {".kulmine/approvals.json", ".kulmine/disabled.json"}


def git(*arguments: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, text=True, check=True).stdout


def checkout_files() -> list[str]:
    """Every file of the checkout, committed or not, except the ones git ignores."""
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    return sorted({name for name in listed if (ROOT / name).is_file()} - UNTESTED_FILES)


def content_hash(files: list[str]) -> str:
    checkout_hash = hashlib.sha256(sys.version.encode())
    for name in files:
        file_hash = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        checkout_hash.update(f"{name}\0{os.access(ROOT / name, os.X_OK)}\0{file_hash}\n".encode())
    return checkout_hash.hexdigest()


def passed_path() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / "kulmine-passed-tests.json"


def load_passed() -> dict[str, list[str]]:
    """The test files that passed, by the hash of the checkout they passed on."""
    try:
        passed_by_hash = json.loads(passed_path().read_text())
    except (OSError, ValueError):
        return {}
    return passed_by_hash if isinstance(passed_by_hash, dict) else {}


def save_passed(checkout_hash: str, files: set[str]) -> None:
    passed_by_hash = load_passed()
    passed_by_hash[checkout_hash] = sorted(files.union(passed_by_hash.pop(checkout_hash, [])))
    draft = passed_path().with_suffix(f".{os.getpid()}")
    try:
        draft.write_text(json.dumps(dict(list(passed_by_hash.items())[-MAX_REMEMBERED_CONTENTS:])))
        draft.replace(passed_path())
    except OSError as error:
        print(f"The next run repeats these tests: {error}", file=sys.stderr)


def tests_in(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    return [test for member in suite
            for test in (tests_in(member) if isinstance(member, unittest.TestSuite) else [member])]


def run_share(file: str, share: int, n_of_shares: int) -> bool:
    """Run every `n_of_shares`-th test of a file, from number `share` on."""
    path = ROOT / file
    tests = tests_in(unittest.TestLoader().discover(str(path.parent), pattern=path.name))
    return unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite(tests[share::n_of_shares])).wasSuccessful()


def start_share(file: str, share: int, n_of_shares: int) -> tuple[str, int, int, str]:
    """The file, its number of tests, how many of them skipped themselves, and the report of the failed ones, empty when
    all pass. The process starts in `/`: the hooks treat a file in a temporary folder as throwaway unless the session
    itself is in that folder, as it is when the tests of a clone start there. The git program itself comes first in its
    `PATH`: on a Mac `/usr/bin/git` only looks for it, which takes twice as long as its answer, thousands of times in a
    run."""
    # A test that forgets its own settings finds no KB and no record of the user.
    empty_home = Path(tempfile.gettempdir()) / "kulmine-tests"
    environment = {**os.environ, "KULMINE_CONFIG_HOME": str(empty_home / "config"), "KULMINE_APP_HOME": str(empty_home / "state"),
                   "PATH": f"{git('--exec-path').strip()}{os.pathsep}{os.environ['PATH']}"}
    command = [sys.executable, "-I", str(ROOT / "run_tests.py"), "--share", str(share), str(n_of_shares), file]
    try:
        completed = subprocess.run(command, cwd="/", env=environment, capture_output=True, text=True, errors="replace",
                                   timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return file, 0, 0, f"No end after {TIMEOUT_SECONDS} seconds."
    counts = [re.search(pattern, completed.stderr, re.M) for pattern in (r"^Ran (\d+) test", r"\bskipped=(\d+)")]
    n_of_tests, n_of_skipped_tests = (int(count[1]) if count else 0 for count in counts)
    report = completed.stderr.strip() or "The process stopped without a report."
    return file, n_of_tests, n_of_skipped_tests, report if completed.returncode else ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Run kulmine's Python tests.")
    parser.add_argument("paths", nargs="*", help="files and folders to test; all of them when missing")
    parser.add_argument("--again", action="store_true", help="run also the files that passed on this same content")
    parser.add_argument("--share", nargs=2, type=int, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.share:
        return 0 if run_share(options.paths[0], *options.share) else 1

    started_at = time.monotonic()
    files = checkout_files()
    chosen_paths = [Path(path).resolve() for path in options.paths] or [ROOT]
    test_files = {name for name in files if re.fullmatch(r"test_\w+\.py", Path(name).name)
                  and not name.startswith("evals/cases/")  # The projects of the cases, with tests of their own.
                  and any(path in (ROOT / name, *(ROOT / name).parents) for path in chosen_paths)}
    if not test_files:
        print("No test file there.")
        return 1
    checkout_hash = content_hash(files)
    skipped_files = set() if options.again else test_files.intersection(load_passed().get(checkout_hash, []))
    n_of_tests_by_file = {name: len(re.findall(r"^ +def test_", (ROOT / name).read_text(), re.M))
                          for name in test_files - skipped_files}
    shares = []
    for name, n_of_tests in sorted(n_of_tests_by_file.items(), key=lambda file_and_count: -file_and_count[1]):
        n_of_shares = n_of_tests // N_OF_TESTS_PER_PROCESS + 1
        shares += [(name, share, n_of_shares) for share in range(n_of_shares)]

    n_of_run_tests, n_of_all_skipped_tests, incomplete_files, failed_files = 0, 0, set(), set()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for name, n_of_tests, n_of_skipped_tests, report in pool.map(lambda share: start_share(*share), shares):
            n_of_run_tests += n_of_tests
            n_of_all_skipped_tests += n_of_skipped_tests
            if n_of_skipped_tests:
                incomplete_files.add(name)
            if report:
                failed_files.add(name)
                print(f"== {name}\n{report}\n", flush=True)
    # After an edit during the run, nobody knows which version each test saw.
    if content_hash(checkout_files()) == checkout_hash:
        save_passed(checkout_hash, set(n_of_tests_by_file) - failed_files - incomplete_files)
    print(f"Ran {n_of_run_tests} tests in {time.monotonic() - started_at:.0f} s, "
          f"{n_of_all_skipped_tests} skipped for what this computer lacks. Test files: "
          f"{len(n_of_tests_by_file) - len(failed_files)} passed, {len(skipped_files)} skipped (they passed on this same "
          f"content), {len(failed_files)} failed{': ' if failed_files else ''}{', '.join(sorted(failed_files))}.")
    return 1 if failed_files else 0


if __name__ == "__main__":
    sys.exit(main())
