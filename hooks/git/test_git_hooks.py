#!/usr/bin/env python3
"""The session noted on each commit, and the turn held while changes are uncommitted: real git commands in a throwaway
repository, with the events Claude Code sends. Run with `python3 -I -m unittest discover -s hooks/git`."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS / "git"))
from note_commits import START_DELAY_SECONDS  # noqa: E402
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

    def run_command(self, command: str, session: str = "s1", agent: str | None = None, folder: Path | None = None) -> dict:
        """Run the agent's Bash command and return the event Claude Code sends after it."""
        started = time.time()
        completed = subprocess.run(["bash", "-c", command], cwd=folder or self.root, env={**self.env, **IDENTITY},
                                   capture_output=True, text=True)
        event = {"session_id": session, "transcript_path": str(self.transcript), "cwd": str(folder or self.root),
                 "tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": "t1",
                 "duration_ms": int((time.time() - started) * 1000)}
        if agent:
            event.update(agent_id=agent, agent_type="Explore")
        if completed.returncode:
            return {**event, "hook_event_name": "PostToolUseFailure", "is_interrupt": False,
                    "error": f"Exit code {completed.returncode}\n{completed.stdout}{completed.stderr}"}
        return {**event, "hook_event_name": "PostToolUse", "tool_response": {
            "stdout": completed.stdout, "stderr": completed.stderr, "interrupted": False, "isImage": False}}

    def bash(self, command: str, **caller: object) -> None:
        self.run_hook("git/note_commits.py", self.run_command(command, **caller))


class NotedCommits(Repository):
    def notes(self, revision: str = "HEAD", folder: Path | None = None) -> list[str]:
        """The authors in the note of the commit, each as `session` or `session agent`."""
        note = self.git("log", "-1", "--notes=kulmine", "--format=%N", revision, folder=folder)
        return [author.replace("Session: ", "").replace("\nAgent: ", " ") for author in note.split("\n\n") if author]

    def test_a_commit_carries_its_session_and_keeps_its_message(self) -> None:
        self.bash("echo 1 >> cart.py && git commit -qam 'Cart: keep the discount'")
        self.assertEqual(self.notes(), ["s1"])
        self.assertEqual(self.git("log", "-1", "--format=%B"), "Cart: keep the discount")
        self.assertEqual(self.notes("HEAD~1"), [])

    def test_a_subagents_commit_carries_its_agent_too(self) -> None:
        self.bash("git commit -q --allow-empty -m 'Add a coupon field'", agent="a1")
        self.assertEqual(self.notes(), ["s1 a1"])

    def test_every_way_of_giving_the_title(self) -> None:
        (self.root / ".git" / "message.txt").write_text("Read from a file\n")
        for command in ("git commit --allow-empty -m \"Say \\\"hello\\\" to \\$USER\"",
                        "git commit -q --allow-empty -m \"$(cat <<'EOF'\nTitle in a heredoc\n\nIt's the body.\nEOF\n)\"",
                        "git commit -q --allow-empty -m wip",
                        "git commit -q --allow-empty \\\n  -m 'On a continued line'",
                        "git commit --allow-empty -F .git/message.txt",
                        "git commit -q --allow-empty -F .git/message.txt",
                        "for step in 1 2; do git commit --allow-empty -m \"Step $step\"; done"):
            self.bash(command)
            self.assertEqual(self.notes(), ["s1"], command)

    def test_a_command_that_commits_and_then_fails(self) -> None:
        self.bash("git commit -q --allow-empty -m 'Before the tests' && false")
        self.assertEqual(self.notes(), ["s1"])

    def test_a_commit_in_another_folder(self) -> None:
        self.git("worktree", "add", "-q", "-b", "coupon", str(self.base / "coupon"))
        self.git("init", "-q", str(self.base / "my blog"))
        (self.root / "docs").mkdir()
        for folder, command in ((self.root, "cd docs && git commit -q --allow-empty -m 'From a subfolder'"),
                                (self.base / "coupon", "git -C ../coupon commit -q --allow-empty -m 'In a worktree'"),
                                (self.base / "coupon", f"W={self.base}/coupon; cd \"$W\" && git commit -q --allow-empty -m V"),
                                (self.base / "my blog", "git -C '../my blog' commit -q --allow-empty -m 'Another repo'")):
            self.bash(command)
            self.assertEqual(self.notes(folder=folder), ["s1"], command)
        self.bash("git commit -q --allow-empty -m 'By a subagent in its worktree'", folder=self.base / "coupon", agent="a1")
        self.assertEqual(self.notes("coupon"), ["s1 a1"])

    def test_a_commit_by_hand_belongs_to_nobody(self) -> None:
        quiet = "git commit -q --allow-empty"
        for command in ("true", "git log -1 --oneline", "git commit -q -m 'Nothing to commit'", quiet + " -m 'By the agent'",
                        quiet + " -m 'By the agent' && " + quiet + " --amend --no-edit",
                        "git commit --allow-empty -F .git/message.txt"):
            (self.root / ".git" / "message.txt").write_text("From a file\n")
            self.commit_by_hand("cart.py", "By hand")
            by_hand = self.git("rev-parse", "HEAD")
            self.bash(command)
            self.assertEqual(self.notes(by_hand), [], command)

    def test_an_old_commit_with_the_same_title_stays_as_it_is(self) -> None:
        self.bash("git commit -q --allow-empty -m 'Start'")
        self.assertEqual((self.notes(), self.notes("HEAD~1")), (["s1"], []))

    def test_an_amended_commit_keeps_its_note_and_a_second_session_adds_itself(self) -> None:
        self.bash("git commit -q --allow-empty -m 'Add a coupon field'")
        self.bash("git commit -q --amend --allow-empty -m 'Add the coupon field'")
        self.assertEqual(self.notes(), ["s1"])
        self.git("commit", "-q", "--amend", "--allow-empty", "-m", "Reworded by hand")
        self.assertEqual(self.notes(), ["s1"])
        self.bash("git commit -q --amend --allow-empty --no-edit", session="s2")
        self.assertEqual(self.notes(), ["s1", "s2"])

    def test_a_rebase_keeps_the_notes_and_claims_no_commit(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.bash("echo 1 > coupon.py && git add . && git commit -q -m 'Add a coupon field'")
        self.commit_by_hand("tax.py", "By hand")
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Meanwhile")
        self.git("switch", "-q", "coupon")
        self.bash("git rebase -q main", session="s2")
        self.assertEqual(self.git("log", "-3", "--format=%s"), "By hand\nAdd a coupon field\nMeanwhile")
        self.assertEqual((self.notes("HEAD~1"), self.notes()), (["s1"], []))

    def test_a_commit_rebased_by_the_same_command(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Meanwhile")
        self.git("switch", "-q", "coupon")
        self.bash("echo 1 > coupon.py && git add . && git commit -qm 'Add a coupon field' && git rebase -q main")
        self.assertEqual(self.notes(), ["s1"])

    def test_the_session_that_settles_a_conflict_is_on_the_commit(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.bash("echo coupon > cart.py && git commit -qam 'Rewrite the cart'")
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Meanwhile")
        self.git("switch", "-q", "coupon")
        self.bash("git rebase -q main", session="s2")
        self.bash("echo both > cart.py && git add cart.py && git rebase --continue", session="s2")
        self.assertEqual(self.notes(), ["s1", "s2"])

    def test_a_merge_commit(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.commit_by_hand("coupon.py", "Add a coupon field")
        self.git("switch", "-q", "main")
        self.bash("git merge -q --no-ff coupon")
        self.assertEqual((self.notes(), self.notes("coupon")), (["s1"], []))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.bash("git merge -q coupon", session="s2")
        self.assertEqual(self.notes(), [])

    def test_hooks_that_write_at_once_lose_no_note(self) -> None:
        events = []
        for n_of_commit in range(8):
            events.append(self.run_command(f"git commit -q --allow-empty -m 'Commit {n_of_commit}'"))
        with ThreadPoolExecutor(len(events)) as pool:
            list(pool.map(lambda event: self.run_hook("git/note_commits.py", event), events))
        self.assertEqual([self.notes(f"HEAD~{n_of_commit}") for n_of_commit in range(8)], [["s1"]] * 8)

    def test_the_repository_keeps_the_rewrite_settings_of_the_user(self) -> None:
        self.git("config", "notes.rewriteRef", "refs/notes/*")
        self.bash("git commit -q --allow-empty -m 'Add a coupon field'")
        self.assertEqual(self.git("config", "--get-all", "notes.rewriteRef"), "refs/notes/*")
        self.git("config", "notes.rewriteRef", "refs/notes/reviews")
        self.bash("git commit -q --allow-empty -m 'Add a tax field'")
        self.bash("git commit -q --allow-empty -m 'Add a tip field'")
        self.assertEqual(self.git("config", "--get-all", "notes.rewriteRef"), "refs/notes/reviews\nrefs/notes/kulmine")

    def test_a_repository_in_the_reftable_format(self) -> None:
        try:
            self.git("init", "-q", "--ref-format=reftable", str(self.base / "blog"))
        except subprocess.CalledProcessError:
            self.skipTest("this git has no reftable format")
        self.bash("git commit -q --allow-empty -m 'First post'", folder=self.base / "blog")
        self.assertEqual(self.notes(folder=self.base / "blog"), ["s1"])

    def test_no_process_starts_without_a_new_reflog_line(self) -> None:
        old = time.time() - START_DELAY_SECONDS - 5
        os.utime(self.root / ".git" / "logs" / "HEAD", (old, old))
        shim = self.base / "bin" / "git"
        shim.parent.mkdir()
        shim.write_text(f"#!/bin/sh\ntouch {self.base}/started\nexit 1\n")
        shim.chmod(0o755)
        event = self.run_command("echo 'Start'")
        self.env["PATH"] = f"{shim.parent}{os.pathsep}{self.env['PATH']}"
        self.run_hook("git/note_commits.py", event)
        self.assertFalse((self.base / "started").exists())
        os.utime(self.root / ".git" / "logs" / "HEAD")
        self.run_hook("git/note_commits.py", event)
        self.assertTrue((self.base / "started").exists())

    def test_silent_in_a_cloud_session_outside_a_repository_and_while_turned_off(self) -> None:
        command = "git commit -q --allow-empty -m 'Add a coupon field'"
        self.bash("git status", folder=self.base)
        self.env["CLAUDE_CODE_REMOTE"] = "true"
        self.bash(command)
        del self.env["CLAUDE_CODE_REMOTE"]
        choose(self.root, "commit_notes", "off")
        self.bash(command)
        self.assertEqual(self.git("for-each-ref", "refs/notes"), "")

    def test_silent_on_a_failure(self) -> None:
        broken = self.base / "broken"
        broken.mkdir()
        (broken / ".git").write_bytes(b"\xff")
        self.bash("git status", folder=broken)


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
