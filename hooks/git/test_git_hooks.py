#!/usr/bin/env python3
"""The turn held while changes are uncommitted: real git commands in a throwaway repository, with the events Claude Code
sends. Run with `python3 -I -m unittest discover -s hooks/git`."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
from settings import choose  # noqa: E402

IDENTITY = {f"GIT_{role}_{part}": "dev@example.com" for role in ("AUTHOR", "COMMITTER") for part in ("NAME", "EMAIL")}


class Repository(unittest.TestCase):
    """A shop's repository with a commit of a minute ago on `main`, and the transcript of session `s1` working in it."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.env = {name: setting for name, setting in os.environ.items()
                    if not name.startswith(("GIT_", "KULMINE_", "CLAUDE"))}
        self.env.update({"HOME": str(self.base), "CLAUDE_PLUGIN_DATA": str(self.base / "data"),
                         "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_EDITOR": "true"})
        self.root = self.base / "shop"
        self.projects = self.base / ".claude" / "projects"
        self.transcript = self.projects / re.sub("[^A-Za-z0-9]", "-", str(self.root)) / "s1.jsonl"
        self.git("init", "-q", "-b", "main", str(self.root), folder=self.base)
        self.commit_by_hand("cart.py", "Start", seconds_ago=60)

    def git(self, *arguments: str, folder: Path | None = None, seconds_ago: int = 0) -> str:
        """A git command the user runs by hand."""
        moment = f"{int(time.time()) - seconds_ago} +0000"
        env = {**self.env, **IDENTITY, "GIT_AUTHOR_DATE": moment, "GIT_COMMITTER_DATE": moment}
        return subprocess.run(["git", *arguments], cwd=folder or self.root, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit_by_hand(self, name: str, title: str, seconds_ago: int = 0) -> None:
        with (self.root / name).open("a", encoding="utf-8") as file:
            file.write(f"{title}\n")
        self.git("add", name)
        self.git("commit", "-q", "-m", title, seconds_ago=seconds_ago)

    def record(self, entry: dict, transcript: Path | None = None, at: float | None = None) -> None:
        """Add an entry to the session's transcript, or to `transcript`, written a second ago or at `at`."""
        file = transcript or self.transcript
        file.parent.mkdir(parents=True, exist_ok=True)
        moment = datetime.fromtimestamp(at or time.time() - 1, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with file.open("a", encoding="utf-8") as entries:
            entries.write(json.dumps({"timestamp": moment, "cwd": str(self.root), **entry}, ensure_ascii=False) + "\n")

    def call(self, tool: str, transcript: Path | None = None, at: float | None = None, **tool_input: str) -> None:
        """Record a tool call."""
        self.record({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": f"toolu_{uuid4().hex}", "name": tool, "input": tool_input}]}}, transcript, at)

    def write(self, name: str, text: str = "new\n", **recorded: object) -> None:
        """Have the session write `name`, a path from the shop's folder."""
        path = self.root / name
        self.call("Write", file_path=str(path), content=text, **recorded)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_hook(self, script: str, event: dict) -> dict | None:
        completed = subprocess.run([sys.executable, str(HOOKS / "run_hook.py"), script], input=json.dumps(event),
                                   capture_output=True, text=True, env=self.env, cwd=event["cwd"])
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))
        return json.loads(completed.stdout) if completed.stdout else None


class RequiredCommit(Repository):
    def setUp(self) -> None:
        super().setUp()
        self.record({"type": "user", "message": {"content": "Fix the cart"}})

    def reason(self, **fields: object) -> str | None:
        event = {"session_id": "s1", "transcript_path": str(self.transcript), "cwd": str(self.root),
                 "hook_event_name": "Stop", "stop_hook_active": False, "background_tasks": [], "session_crons": [],
                 "last_assistant_message": "Fixed.", **fields}
        return (self.run_hook("git/require_commit.py", event) or {}).get("reason")

    def test_files_of_any_kind_left_on_the_default_branch(self) -> None:
        self.write("cart.py")
        self.write("docs/cart.md")
        reason = self.reason()
        self.assertIn("- `cart.py`, `docs/cart.md` on `main`, the default branch\n", reason)
        self.assertIn("Commit every change you make", reason)

    def test_on_another_branch_and_on_a_detached_head(self) -> None:
        self.write("cart.py")
        self.git("switch", "-q", "-c", "coupon")
        self.assertIn("- `cart.py` on `coupon`\n", self.reason())
        self.git("switch", "-q", "--detach")
        self.assertIn("- `cart.py` on a detached HEAD\n", self.reason())

    def test_the_remotes_default_branch_counts_over_the_usual_names(self) -> None:
        self.git("branch", "-m", "trunk")
        self.git("clone", "-q", str(self.root), str(self.base / "clone"))
        self.root = self.base / "clone"
        self.write("cart.py")
        self.assertIn("on `trunk`, the default branch", self.reason())
        self.git("switch", "-q", "-c", "main")
        self.assertIn("on `main`\n", self.reason())

    def test_the_first_commit_of_a_repository_stays_on_its_branch(self) -> None:
        self.root = self.base / "blog"
        self.git("init", "-q", "-b", "main", str(self.root), folder=self.base)
        self.write("post.md")
        self.assertIn("- `post.md` on `main`\n", self.reason())

    def test_committed_and_ignored_files_let_the_turn_end(self) -> None:
        (self.root / ".gitignore").write_text("*.log\n")
        self.git("add", ".gitignore")
        self.write("cart.py")
        self.write("debug.log")
        self.git("commit", "-q", "-am", "Fix the cart")
        self.assertIsNone(self.reason())

    def test_a_file_asked_about_counts_again_once_written_again(self) -> None:
        now = time.time()
        self.write("cart.py", at=now - 5)
        self.assertIn("- `cart.py` on", self.reason(commit_asked_at=now - 9))
        self.assertIsNone(self.reason(commit_asked_at=now - 3))
        self.write("tax.py")
        self.assertIn("- `tax.py` on", self.reason(commit_asked_at=now - 3))
        self.write("cart.py", "newer\n")
        self.assertIn("- `cart.py`, `tax.py` on", self.reason(commit_asked_at=now - 3))

    def test_other_peoples_changes_are_theirs(self) -> None:
        self.commit_by_hand("tax.py", "Add the tax", seconds_ago=60)
        (self.root / "cart.py").write_text("by the user\n")
        self.call("Bash", command="git checkout main")
        self.assertIsNone(self.reason())
        self.write("tax.py")
        self.assertIn("- `tax.py` on", self.reason())

    def test_a_file_written_right_after_its_commit_counts(self) -> None:
        self.commit_by_hand("cart.py", "By hand")
        self.write("cart.py", at=time.time())
        self.assertIn("- `cart.py` on", self.reason())

    def test_a_later_edit_by_hand_on_a_committed_file_is_the_users(self) -> None:
        self.write("cart.py")
        self.git("commit", "-q", "-am", "Fix the cart")
        (self.root / "cart.py").write_text("by the user\n")
        self.assertIsNone(self.reason())

    def test_a_subagents_files_count(self) -> None:
        self.write("cart.py", transcript=self.transcript.with_suffix("") / "subagents" / "agent-a1.jsonl")
        self.assertIn("- `cart.py` on", self.reason())

    def test_deleted_and_renamed_files(self) -> None:
        for name in ("tax.py", "[id].py"):
            self.commit_by_hand(name, f"Add {name}", seconds_ago=60)
        self.call("Bash", command="git mv tax.py vat.py && rm '[id].py'")
        self.git("mv", "tax.py", "vat.py")
        self.git("rm", "-q", "--", ":(literal)[id].py")
        self.assertIn("- `[id].py`, `vat.py` on", self.reason())

    def test_worktrees_and_submodules_the_session_wrote_in(self) -> None:
        self.git("worktree", "add", "-q", "-b", "coupon", ".worktrees/coupon")
        self.git("clone", "-q", str(self.root), str(self.base / "lib"))
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(self.base / "lib"), "lib")
        self.git("commit", "-q", "-m", "Add the library")
        self.write(".worktrees/coupon/coupon.py")
        self.write("lib/cart.py")
        reason = self.reason()
        self.assertIn("- `.worktrees/coupon/coupon.py` on `coupon`\n", reason)
        self.assertIn("- `lib/cart.py` on `main`, the default branch\n", reason)

    def test_another_repository_is_left_alone(self) -> None:
        self.git("init", "-q", str(self.base / "blog"))
        self.write("../blog/post.md")
        self.assertIsNone(self.reason())

    def test_silent_while_something_is_under_way(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.commit_by_hand("cart.py", "Coupon", seconds_ago=60)
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Tax", seconds_ago=60)
        self.write("tax.py")
        self.assertIsNone(self.reason(background_tasks=[{"id": "b1", "type": "shell"}]))
        self.assertIsNone(self.reason(session_crons=[{"id": "c1"}]))
        for command in ("merge", "rebase"):
            subprocess.run(["git", command, "-q", "coupon"], cwd=self.root, env={**self.env, **IDENTITY},
                           capture_output=True)
            self.assertIsNone(self.reason(), command)
            self.git(command, "--abort")
        self.assertIsNotNone(self.reason())

    def test_silent_outside_a_repository_and_while_turned_off(self) -> None:
        self.write("cart.py")
        self.assertIsNone(self.reason(cwd=str(self.base)))
        choose(self.root, "commits", "off")
        self.assertIsNone(self.reason())


if __name__ == "__main__":
    unittest.main()
