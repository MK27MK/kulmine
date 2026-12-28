#!/usr/bin/env python3
"""The files a session wrote, read from its transcript and its subagents'. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
from transcript import writing_calls, written_by_session  # noqa: E402

PATHS = ["cart.py", "docs/cart.py", "reading list.md"]
# Start and end of a call, in seconds from now: `setUp` writes the files now.
BEFORE, MEANWHILE, AFTER = (-60, -50), (-5, 5), (50, 60)


class WrittenBySession(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sandbox = Path(folder.name).resolve()
        self.root = self.checkout("shop")
        self.transcript = self.sandbox / "s1.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "message": {"content": "Fix the cart"}}) + "\n")
        for path in PATHS:
            (self.root / path).parent.mkdir(exist_ok=True)
            (self.root / path).write_text("new\n")

    def checkout(self, name: str) -> Path:
        root = self.sandbox / name
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        return root

    def call(self, tool: str, when: tuple[float, float] = MEANWHILE, transcript: Path | None = None,
             folder: Path | None = None, allowed_at: int | None = None, decision: str = "accept", is_error: bool = False,
             has_result: bool = True, **tool_input: str) -> None:
        """Record a tool call in the session's transcript, or in `transcript`."""
        timestamps = [datetime.fromtimestamp(time.time() + seconds, timezone.utc).isoformat()
                      for seconds in (when[0], allowed_at or 0, when[1])]
        tool_use_id = f"toolu_{timestamps[0]}"
        entries = [{"type": "assistant", "cwd": str(folder or self.root), "timestamp": timestamps[0],
                    "message": {"content": [{"type": "tool_use", "id": tool_use_id, "name": tool, "input": tool_input}]}}]
        if allowed_at is not None:  # Claude Code writes this row before the call's own as often as after it.
            entries.insert(0, {"type": "call-started", "timestamp": timestamps[1], "toolUseId": tool_use_id, "name": tool})
        if has_result:
            entries.append({"type": "user", "timestamp": timestamps[2], "permissionDecision": {"decision": decision},
                            "message": {"content": [{"type": "tool_result", "tool_use_id": tool_use_id, "content": "",
                                                     "is_error": is_error}]}})
        with (transcript or self.transcript).open("a", encoding="utf-8") as transcript_file:
            transcript_file.writelines(json.dumps(entry) + "\n" for entry in entries)

    def written(self, counts_doubts: bool = False) -> set[str]:
        return set(written_by_session(self.root, writing_calls(str(self.transcript)), PATHS, counts_doubts))

    def assertWritten(self, command: str, paths: list[str], counts_doubts: bool = False, **call: object) -> None:
        """The session wrote `paths` when all it did was run `command`."""
        self.transcript.write_text("")
        self.call("Bash", command=command, **call)
        self.assertEqual(self.written(counts_doubts), set(paths), command)

    def test_an_edit_tool_wrote_its_file(self) -> None:
        self.call("Write", file_path=str(self.root / "cart.py"))
        self.call("Edit", BEFORE, file_path=str(self.root / "docs" / "cart.py"))
        self.call("Edit", AFTER, file_path=str(self.root / "reading list.md"))
        self.assertEqual(self.written(), {"cart.py", "docs/cart.py"})

    def test_an_edit_that_failed_wrote_nothing(self) -> None:
        self.call("Edit", file_path=str(self.root / "cart.py"), is_error=True)
        self.assertEqual(self.written(), set())

    def test_the_time_of_a_write_is_the_files_until_somebody_writes_it_again(self) -> None:
        for when, seconds_ago in ((MEANWHILE, 0), (BEFORE, 50)):
            self.transcript.write_text("")
            self.call("Edit", when, file_path=str(self.root / "cart.py"))
            written_at = written_by_session(self.root, writing_calls(str(self.transcript)), PATHS)["cart.py"]
            self.assertAlmostEqual(time.time() - written_at, seconds_ago, delta=2)

    def test_a_link_leaves_the_edit_to_its_target(self) -> None:
        (self.root / "basket.py").symlink_to("cart.py")
        self.call("Edit", file_path=str(self.root / "cart.py"))
        calls = writing_calls(str(self.transcript))
        self.assertEqual(set(written_by_session(self.root, calls, ["cart.py", "basket.py"])), {"cart.py"})

    def test_a_disk_that_cuts_the_time_of_a_write_to_the_second(self) -> None:
        second = int(time.time())
        self.call("Write", (second + 0.5 - time.time(), 5), file_path=str(self.root / "cart.py"))
        with mock.patch("transcript.change_times", return_value=(second, second)):
            self.assertEqual(self.written(), {"cart.py"})

    def test_a_call_that_a_later_request_repeats_keeps_its_times(self) -> None:
        self.call("Bash", command="touch *.py")
        entries = [json.loads(line) for line in self.transcript.read_text(encoding="utf-8").splitlines()[1:]]
        with self.transcript.open("a", encoding="utf-8") as transcript_file:
            for entry in entries:
                transcript_file.write(json.dumps({"type": "api-request-blob", "message": entry["message"]}) + "\n")
        self.assertEqual(self.written(), set(PATHS))

    def test_a_subagents_calls_count_at_any_depth(self) -> None:
        for name, path in (("agent-a1.jsonl", "cart.py"), ("workflows/run/agent-a2.jsonl", "docs/cart.py")):
            transcript = self.sandbox / "s1" / "subagents" / name
            transcript.parent.mkdir(parents=True, exist_ok=True)
            self.call("Write", transcript=transcript, file_path=str(self.root / path))
        self.assertEqual(self.written(), {"cart.py", "docs/cart.py"})

    def test_a_shell_command_wrote_the_files_that_changed_while_it_ran(self) -> None:
        for command in ("sed -i '' 's/a/b/' \"$(git rev-parse --show-toplevel)\"/*.py", "npm install left-pad",
                        "for script in *; do echo 1 > \"$script\"; done", "git apply < fix.diff",
                        "python3 -c \"import shutil; shutil.copytree('a', 'b')\"", "perl -pi -e 's/a/b/' *.py",
                        "find . -name '*.py' -delete", "git -C . checkout -q main -- .", "ruff format .", "gofmt -w ."):
            for when, paths in ((BEFORE, []), (MEANWHILE, PATHS), (AFTER, [])):
                self.assertWritten(command, paths, when=when)

    def test_a_command_that_writes_nothing_leaves_a_change_to_somebody_else(self) -> None:
        for command in ("npm test", "sleep 5; cat *.py", "make 2>/dev/null", "git stash list", "git log --grep merge",
                        "git log --format=%s", "docker ps --format json"):
            self.assertWritten(command, [])

    def test_a_command_runs_once_the_user_allows_it(self) -> None:
        self.assertWritten("touch *.py", PATHS, when=(-60, 60))
        self.assertWritten("touch *.py", [], when=(-60, 60), allowed_at=40)
        self.assertWritten("touch *.py", [], when=(-60, 60), decision="reject")

    def test_a_program_wrote_the_file_it_names(self) -> None:
        self.assertWritten("python3 format.py ./docs/cart.py", ["cart.py", "docs/cart.py"])
        self.assertWritten("python3 format.py reading\\ list.md", ["reading list.md"])
        self.assertWritten("python3 format.py old_cart.py cart.pyi", [])

    def test_a_script_wrote_the_file_it_names(self) -> None:
        script = self.sandbox / "patches" / "round.py"
        script.parent.mkdir()
        script.write_text("for path in ('docs/cart.py', 'tax.py'): round_prices(path)")
        for command in ("python3 <patches>/round.py", "P=<patches>; python3 $P/round.py", "cd ../patches && python3 round.py"):
            self.assertWritten(command.replace("<patches>", str(script.parent)), ["cart.py", "docs/cart.py"])
        self.assertWritten("python3 gone.py", [])

    def test_an_mcp_tool_wrote_the_file_it_names(self) -> None:
        self.call("mcp__serena__replace_symbol_body", relative_path="docs/cart.py", body="new")
        self.assertEqual(self.written(), {"cart.py", "docs/cart.py"})

    def test_a_deleted_file(self) -> None:
        shutil.rmtree(self.root / "docs")
        (self.root / "cart.py").unlink()
        self.assertWritten("rm *.py", PATHS)
        # Any later change in the folder hides the time of the deletion.
        self.assertWritten("rm -r docs", ["docs/cart.py"], when=BEFORE)
        self.assertWritten("rm cart.py", ["cart.py", "docs/cart.py"], when=BEFORE)
        self.assertWritten("wc cart.py", [], when=BEFORE)

    def test_a_command_writes_in_the_checkouts_it_works_in(self) -> None:
        blog = self.checkout("blog")
        self.assertWritten("touch *.py", [], folder=blog)
        for command in ("cd .. && cd shop && touch *.py", "git -C ../shop checkout main -- .", "S=<shop>; touch $S/*.py",
                        "touch \"<shop>\"/*.py", "bash -c 'cd ../shop; touch *.py'"):
            self.assertWritten(command.replace("<shop>", str(self.root)), PATHS, folder=blog)

    def test_a_commit_in_a_submodule_changes_the_submodule(self) -> None:
        self.call("Bash", command="git commit -m 'Round prices'", folder=self.checkout("shop/library"))
        calls = writing_calls(str(self.transcript))
        self.assertEqual(set(written_by_session(self.root, calls, ["library", *PATHS])), {"library"})

    def test_a_checkout_without_changes_costs_no_look_at_the_calls(self) -> None:
        calls = mock.MagicMock()
        self.assertEqual(written_by_session(self.root, calls, []), {})
        calls.__iter__.assert_not_called()

    def test_a_command_that_only_reads_leaves_the_file_it_names_to_somebody_else(self) -> None:
        for command in ("cat cart.py", "grep -n price docs/cart.py | head", "sleep 5; git diff cart.py",
                        "grep 'git merge' cart.py > /dev/null"):
            self.assertWritten(command, [], counts_doubts=True)

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Ada", "-c", "user.email=ada@example.com", *arguments],
                       check=True, capture_output=True)

    def merge_prices(self) -> None:
        """The user commits the three files on a branch, then merges it, from a terminal."""
        self.git("commit", "-q", "--allow-empty", "-m", "Open the shop")
        self.git("switch", "-q", "-c", "prices")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "Round prices")
        self.git("switch", "-q", "-")
        self.git("merge", "-q", "prices")

    def test_a_merge_of_the_user_while_a_command_runs_is_theirs(self) -> None:
        self.merge_prices()
        for command in ("npm run format", "python3 test_cart.py cart.py", "touch notes.md"):
            self.assertWritten(command, [], counts_doubts=True)
        self.assertWritten("git merge -q prices", PATHS)
        self.assertWritten("git status && git switch -q main && npm install", PATHS)

    def test_a_file_the_session_named_before_the_users_merge_is_theirs(self) -> None:
        self.merge_prices()
        self.assertWritten("touch cart.py", [], when=BEFORE, counts_doubts=True)
        self.call("mcp__ccd_session__start_session", BEFORE, prompt="Fix cart.py, then write the test")
        self.assertEqual(self.written(counts_doubts=True), set())

    def test_a_file_the_users_merge_deleted_is_theirs(self) -> None:
        self.git("add", ".")
        self.git("commit", "-q", "-m", "Open the shop")
        self.git("switch", "-q", "-c", "no-cart")
        self.git("rm", "-q", "cart.py")
        self.git("commit", "-q", "-m", "Remove the cart")
        self.git("switch", "-q", "-")
        self.git("merge", "-q", "no-cart")
        later = time.time() + 30  # A later change in the folder hides the time of the deletion.
        self.call("Bash", BEFORE, command="rm -f cart.py.bak && python3 test_cart.py cart.py")
        calls = writing_calls(str(self.transcript))
        with mock.patch("transcript.change_times", return_value=(later, later)):
            self.assertEqual(written_by_session(self.root, calls, ["cart.py"]), {})

    def test_a_file_the_session_deleted_after_the_users_merge_is_the_sessions(self) -> None:
        self.merge_prices()
        (self.root / "cart.py").unlink()
        for counts_doubts in (False, True):
            self.assertWritten("rm cart.py", ["cart.py"], counts_doubts=counts_doubts)

    def test_a_file_changed_after_the_users_merge_is_the_sessions(self) -> None:
        self.merge_prices()
        (self.root / "cart.py").write_text("rounded\n")
        self.assertWritten("npm run format", ["cart.py"])
        self.call("Edit", file_path=str(self.root / "docs" / "cart.py"))
        self.assertEqual(self.written(), {"cart.py", "docs/cart.py"})

    def test_the_approvals_are_the_users(self) -> None:
        approvals = self.root / ".kulmine" / "approvals.json"
        approvals.parent.mkdir()
        approvals.write_text("{}")
        self.call("Bash", command="npm run format")
        calls = writing_calls(str(self.transcript))
        self.assertEqual(written_by_session(self.root, calls, [".kulmine/approvals.json"]), {})

    def test_a_stash_gives_back_everybodys_changes(self) -> None:
        for command in ("git stash -q && git merge main && git stash pop", "git pull -q --rebase",
                        "git rebase --autostash main"):
            self.assertWritten(command, [])
            self.assertWritten(command, PATHS, counts_doubts=True)

    def test_doubts_count_only_where_asked(self) -> None:
        self.assertWritten("rm cart.py.bak && touch cart.py", [], when=BEFORE)
        self.assertWritten("touch docs/cart.py", ["cart.py", "docs/cart.py"], when=BEFORE, counts_doubts=True)
        self.assertWritten("cat cart.py", [], when=BEFORE, counts_doubts=True)
        self.assertWritten("touch *.py", [], when=BEFORE, has_result=False)
        self.assertWritten("touch *.py", PATHS, when=BEFORE, has_result=False, counts_doubts=True)
        self.transcript.unlink()
        self.assertEqual((self.written(), self.written(counts_doubts=True)), (set(), set(PATHS)))


if __name__ == "__main__":
    unittest.main()
