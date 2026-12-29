#!/usr/bin/env python3
"""The session noted on each commit, and the turn held while changes are uncommitted: real git commands in a throwaway
repository, with the events Claude Code sends. Run with `python3 -I -m unittest discover -s hooks/git`."""

from __future__ import annotations

import json
import os
import re
import shutil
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
SHELL = shutil.which("zsh") or "bash"  # The Bash tool runs the user's shell: zsh on a Mac.
EMPTY_COMMIT = "git commit -q --allow-empty"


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

    def save(self, name: str) -> None:
        """Have the user save a file, once the agent's last call is over: the transcript's times stop at the millisecond."""
        time.sleep(0.01)
        (self.root / name).write_text("by the user\n")

    def record(self, entry: dict, transcript: Path | None = None, at: float | None = None) -> None:
        """Add an entry to the session's transcript, or to `transcript`, written now or at `at`."""
        file = transcript or self.transcript
        file.parent.mkdir(parents=True, exist_ok=True)
        moment = datetime.fromtimestamp(at or time.time(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with file.open("a", encoding="utf-8") as transcript_file:
            json.dump({"timestamp": moment, "cwd": str(self.root), **entry}, transcript_file, ensure_ascii=False)
            transcript_file.write("\n")

    def call(self, tool: str, transcript: Path | None = None, at: float | None = None, cwd: Path | None = None,
             **tool_input: str) -> str:
        """Record a tool call and return its id."""
        tool_use_id = f"toolu_{uuid4().hex}"
        self.record({"type": "assistant", "cwd": str(cwd or self.root), "message": {"content": [
            {"type": "tool_use", "id": tool_use_id, "name": tool, "input": tool_input}]}}, transcript, at)
        return tool_use_id

    def finish(self, tool_use_id: str, transcript: Path | None = None, **fields: object) -> None:
        """Record the result of a tool call."""
        self.record({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": tool_use_id, "content": ""}]}, **fields}, transcript)

    def write(self, name: str, text: str = "new\n", transcript: Path | None = None) -> None:
        """Have the session write `name`, a path from the shop's folder."""
        path = self.root / name
        tool_use_id = self.call("Write", transcript, file_path=str(path), content=text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.finish(tool_use_id, transcript)

    def run_hook(self, script: str, event: dict) -> dict | None:
        completed = subprocess.run([sys.executable, str(HOOKS / "run_hook.py"), script], input=json.dumps(event),
                                   capture_output=True, text=True, env=self.env, cwd=event["cwd"])
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))
        return json.loads(completed.stdout) if completed.stdout else None

    def run_command(self, command: str, session: str = "s1", agent: str | None = None, folder: Path | None = None,
                    seconds_waited: int = 0) -> dict:
        """Run the agent's Bash command, as if it had started `seconds_waited` ago, and return the event Claude Code sends
        after it."""
        transcript = self.transcript.with_name(f"{session}.jsonl")
        author_transcript = transcript.with_suffix("") / "subagents" / f"agent-{agent}.jsonl" if agent else transcript
        started = time.time() - seconds_waited
        tool_use_id = self.call("Bash", author_transcript, started, folder, command=command)
        completed = subprocess.run([SHELL, "-c", command], cwd=folder or self.root, env={**self.env, **IDENTITY},
                                   capture_output=True, text=True)
        self.finish(tool_use_id, author_transcript)
        event = {"session_id": session, "transcript_path": str(transcript), "cwd": str(folder or self.root),
                 "tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": tool_use_id,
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
        (self.root / ".git" / "title").write_text("Read from a file\n")
        self.git("config", "alias.ci", "commit")
        for command in (*(f"{EMPTY_COMMIT} {arguments}" for arguments in (
                            "-m \"Say \\\"hello\\\" to \\$USER\"", "-m 'It'\\''s ready'", "-m $'Tab'", "-m wip",
                            "-m \"$(cat <<'EOF'\nTitle in a heredoc\n\nIt's the body.\nEOF\n)\"", "-m \"$(cat .git/title)\"",
                            "-m \"Release $(date +%Y)\"", "\\\n  -m 'On a continued line'", "-F .git/title")),
                        "git commit --allow-empty -F .git/title", "git ci -q --allow-empty -m 'By an alias'",
                        "for step in 1 2; do git commit --allow-empty -m \"Step $step\"; done",
                        f"for step in 1 2; do {EMPTY_COMMIT} -m \"Step $step\"; done"):
            before = self.git("rev-parse", "HEAD")
            self.bash(command)
            new_commits = self.git("rev-list", f"{before}..HEAD").split()
            self.assertEqual(len(new_commits), 2 if command.startswith("for") else 1, command)
            self.assertEqual([self.notes(sha) for sha in new_commits], [["s1"]] * len(new_commits), command)

    def test_a_command_that_commits_and_then_fails(self) -> None:
        self.bash("git commit -q --allow-empty -m 'Before the tests' && false")
        self.assertEqual(self.notes(), ["s1"])

    def test_a_commit_a_script_shows(self) -> None:
        (self.root / "release.sh").write_text("git commit --allow-empty -m Release\n")
        self.bash("sh release.sh")
        self.assertEqual(self.notes(), ["s1"])

    def test_an_event_without_the_duration_of_the_command(self) -> None:
        event = self.run_command("git commit -q --allow-empty -m 'Add a coupon field'")
        del event["duration_ms"]
        self.run_hook("git/note_commits.py", event)
        self.assertEqual(self.notes(), ["s1"])

    def test_a_commit_in_another_folder(self) -> None:
        self.git("worktree", "add", "-q", "-b", "coupon", str(self.base / "coupon"))
        self.git("init", "-q", str(self.base / "my blog"))
        (self.root / "docs").mkdir()
        for folder, command in ((self.root, "cd docs && git commit -q --allow-empty -m 'From a subfolder'"),
                                (self.base / "coupon", "git -C ../coupon commit -q --allow-empty -m 'In a worktree'"),
                                (self.base / "coupon", f"W={self.base}/coupon; cd \"$W\" && {EMPTY_COMMIT} -m Variable"),
                                (self.base / "my blog", "git -C '../my blog' commit -q --allow-empty -m 'Another repo'")):
            self.bash(command)
            self.assertEqual(self.notes(folder=folder), ["s1"], command)
        self.bash("git commit -q --allow-empty -m 'By a subagent in its worktree'", folder=self.base / "coupon", agent="a1")
        self.assertEqual(self.notes("coupon"), ["s1 a1"])

    def test_a_commit_by_hand_belongs_to_nobody(self) -> None:
        (self.root / ".git" / "title").write_text("From a file\n")
        for command in ("git log --oneline | grep 'By hand'", "git commit -q -m 'Nothing to commit'",
                        f"{EMPTY_COMMIT} -m 'By hand'", f"{EMPTY_COMMIT} -F .git/title",
                        f"{EMPTY_COMMIT} -m 'By the agent' && {EMPTY_COMMIT} --amend --no-edit"):
            for seconds_ago, seconds_waited in ((3, 0), (3, 5)):  # Before the command and while it ran.
                self.commit_by_hand("cart.py", "By hand", seconds_ago)
                by_hand = self.git("rev-parse", "HEAD")
                self.bash(command, seconds_waited=seconds_waited)
                self.assertEqual(self.notes(by_hand), [], command)
        self.commit_by_hand("cart.py", "By hand", seconds_ago=3)
        self.bash("git commit -q -F .git/title")  # Git finds nothing left to commit.
        self.assertEqual(self.notes(), [])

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

    def test_all_the_notes_are_one_commit_more(self) -> None:
        for n_of_commit in range(3):
            self.bash(f"git commit -q --allow-empty -m 'Commit {n_of_commit}'")
        everywhere, on_the_branch = (self.git("log", *scope, "--format=%h").split() for scope in (["--all"], []))
        self.assertEqual(len(everywhere), len(on_the_branch) + 1)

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
            self.skipTest("this git lacks the reftable format")
        self.bash("git commit -q --allow-empty -m 'First post'", folder=self.base / "blog")
        self.assertEqual(self.notes(folder=self.base / "blog"), ["s1"])

    def test_no_process_starts_without_a_new_reflog_line(self) -> None:
        long_ago = time.time() - START_DELAY_SECONDS - 5
        os.utime(self.root / ".git" / "logs" / "HEAD", (long_ago, long_ago))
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
        for variable, switch in (("CLAUDE_CODE_REMOTE", "true"), ("KULMINE_STYLE", "off")):
            self.env[variable] = switch
            self.bash(command)
            del self.env[variable]
        choose(self.root, "commit_notes", "off")
        self.bash(command)
        self.assertEqual(self.git("for-each-ref", "refs/notes"), "")

    def test_silent_on_a_failure(self) -> None:
        broken = self.base / "broken"
        broken.mkdir()
        (broken / ".git").write_bytes(b"\xff")
        self.bash("git status", folder=broken)


class RequiredCommit(Repository):
    def reason(self, **fields: object) -> str | None:
        event = {"session_id": "s1", "transcript_path": str(self.transcript), "cwd": str(self.root),
                 "hook_event_name": "Stop", "stop_hook_active": False, "background_tasks": [], "session_crons": [],
                 "last_assistant_message": "Fixed.", **fields}
        return (self.run_hook("git/require_commit.py", event) or {}).get("reason")

    def places(self, **fields: object) -> list[str]:
        """The lines of the request that name the uncommitted files."""
        named_files, _, _ = (self.reason(**fields) or "").partition("Commit your changes")
        return re.findall(r"^- (`.*? on .*)$", named_files, re.M)

    def test_files_of_any_kind_left_on_the_default_branch(self) -> None:
        self.write("cart.py")
        self.write("docs/cart.md")
        self.assertEqual(self.places(), ["`cart.py`, `docs/cart.md` on the default branch `main`"])
        self.assertIn("Commit every change you make", self.reason())

    def test_on_another_branch_and_on_a_detached_head(self) -> None:
        self.write("cart.py")
        self.git("switch", "-q", "-c", "coupon")
        self.assertEqual(self.places(), ["`cart.py` on `coupon`"])
        self.git("switch", "-q", "--detach")
        self.assertEqual(self.places(), ["`cart.py` on a detached HEAD"])

    def test_the_remotes_default_branch_counts_over_the_usual_names(self) -> None:
        self.git("branch", "-m", "trunk")
        self.git("clone", "-q", str(self.root), str(self.base / "clone"))
        self.root = self.base / "clone"
        self.write("cart.py")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `trunk`"])
        self.git("switch", "-q", "-c", "main")
        self.assertEqual(self.places(), ["`cart.py` on `main`"])

    def test_a_default_branch_named_in_the_users_configuration(self) -> None:
        self.git("config", "init.defaultBranch", "develop")
        self.git("branch", "-m", "develop")
        self.write("cart.py")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `develop`"])

    def test_a_long_list_of_files_is_cut(self) -> None:
        self.run_command("mkdir pages && touch pages/{a..l}.md")
        self.assertIn(", `pages/j.md` and 2 more on the default branch `main`", self.reason())

    def test_new_files_stay_out_where_the_user_hides_them(self) -> None:
        self.git("config", "status.showUntrackedFiles", "no")
        self.write("notes.md")
        self.assertIsNone(self.reason())
        self.write("cart.py")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `main`"])

    def test_the_first_commit_of_a_repository_stays_on_its_branch(self) -> None:
        self.root = self.base / "blog"
        self.git("init", "-q", "-b", "main", str(self.root), folder=self.base)
        self.write("post.md")
        self.assertEqual(self.places(), ["`post.md` on `main`"])

    def test_committed_and_ignored_files_let_the_turn_end(self) -> None:
        (self.root / ".gitignore").write_text("*.log\n")
        self.git("add", ".gitignore")
        self.write("cart.py")
        self.write("debug.log")
        self.git("commit", "-q", "-am", "Fix the cart")
        self.assertIsNone(self.reason())

    def test_after_a_request_the_check_waits_for_a_commit(self) -> None:
        self.write("cart.py")
        self.write("tax.py")
        asked_at = time.time()
        self.write("coupon.py")
        self.assertIsNone(self.reason(commit_asked_at=asked_at))
        self.run_command("git add tax.py && git commit -qm 'Add the tax'")
        self.assertEqual(self.places(commit_asked_at=asked_at), ["`coupon.py` on the default branch `main`"])

    def test_after_a_commit_that_failed_the_request_stays_open(self) -> None:
        self.write("cart.py")
        asked_at = time.time()
        (self.root / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\nexit 1\n")
        (self.root / ".git" / "hooks" / "pre-commit").chmod(0o755)
        self.run_command("git commit -qam 'Fix the cart'")
        self.assertEqual(self.places(commit_asked_at=asked_at), ["`cart.py` on the default branch `main`"])

    def test_the_changes_of_the_user_stay_with_the_user(self) -> None:
        self.commit_by_hand("tax.py", "Add the tax", seconds_ago=60)
        self.run_command("git checkout main")
        self.save("cart.py")
        self.run_command("sleep 0.1; cat tax.py", seconds_waited=5)
        self.assertIsNone(self.reason())
        self.write("tax.py")
        self.assertEqual(self.places(), ["`tax.py` on the default branch `main`"])

    def test_a_file_the_user_saves_over_the_agents_change_counts_until_a_commit(self) -> None:
        self.write("cart.py")
        self.save("cart.py")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `main`"])
        self.run_command("git switch -qc coupon && git commit -qam 'Fix the cart' && git switch -q main")
        self.save("cart.py")
        self.assertIsNone(self.reason())

    def test_the_commit_of_a_merge_holds_the_conflict_the_agent_settled(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.commit_by_hand("cart.py", "Coupon", seconds_ago=60)
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Tax", seconds_ago=60)
        self.run_command("git merge -q coupon")
        self.write("cart.py")
        self.run_command("git commit -qam 'Merge the coupon'")
        self.save("cart.py")
        self.assertIsNone(self.reason())

    def test_a_change_a_later_commit_left_out(self) -> None:
        self.write("cart.py", "first\n")
        self.run_command("git add cart.py")
        self.write("cart.py", "second\n")
        self.run_command("git commit -qm 'Fix the cart'")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `main`"])

    def test_a_subagents_files_count(self) -> None:
        self.write("cart.py", transcript=self.transcript.with_suffix("") / "subagents" / "agent-a1.jsonl")
        self.assertEqual(self.places(), ["`cart.py` on the default branch `main`"])

    def test_deleted_and_renamed_files(self) -> None:
        for name in ("tax.py", "[id].py"):
            self.commit_by_hand(name, f"Add {name}", seconds_ago=60)
        self.run_command("git mv tax.py vat.py && rm '[id].py'")
        self.assertEqual(self.places(), ["`[id].py`, `tax.py`, `vat.py` on the default branch `main`"])

    def test_every_checkout_the_session_wrote_in(self) -> None:
        self.run_command("git worktree add -q -b coupon .worktrees/coupon")
        self.git("init", "-q", "-b", "main", str(self.base / "blog"))
        self.write(".worktrees/coupon/coupon.py")
        self.write("../blog/post.md")
        self.assertEqual(self.places(), ["`../blog/post.md` on `main`", "`.worktrees/coupon/coupon.py` on `coupon`"])
        self.assertEqual(self.places(cwd=str(self.base)), [
            "`blog/post.md` on `main`", "`shop/.worktrees/coupon/coupon.py` on `coupon`"])
        choose(self.base / "blog", "commits", "off")
        self.assertEqual(self.places(), ["`.worktrees/coupon/coupon.py` on `coupon`"])

    def test_a_worktree_the_agent_works_in_with_commands(self) -> None:
        self.git("worktree", "add", "-q", "-b", "coupon", str(self.base / "coupon"))
        (self.base / "format.sh").write_text("echo formatted > $1\n")
        self.run_command("sh ../format.sh cart.py", folder=self.base / "coupon")
        self.save("cart.py")
        self.assertEqual(self.places(), ["`../coupon/cart.py` on `coupon`"])
        self.run_command("cd ../coupon && echo new > tax.py")
        self.save("tax.py")
        self.assertEqual(self.places(), ["`../coupon/cart.py`, `../coupon/tax.py` on `coupon`"])

    def test_a_submodule_and_its_commit(self) -> None:
        self.git("clone", "-q", str(self.root), str(self.base / "lib"))
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(self.base / "lib"), "lib")
        self.git("commit", "-q", "-m", "Add the library")
        self.write("lib/cart.py")
        self.assertEqual(self.places(), ["`lib/cart.py` on the default branch `main`"])
        self.run_command("git commit -qam 'Fix the library'", folder=self.root / "lib")
        self.assertEqual(self.places(), ["`lib` on the default branch `main`"])
        self.run_command("git commit -qam 'Take the fixed library'")
        self.write("lib/cart.py", "newer\n")
        self.assertEqual(self.places(), ["`lib/cart.py` on the default branch `main`"])

    def test_a_throwaway_repository_in_a_temporary_folder(self) -> None:
        self.env["TMPDIR"] = str(self.base / "tmp")
        self.git("init", "-q", "-b", "main", str(self.base / "tmp" / "lab"))
        self.write("../tmp/lab/try.py")
        self.assertIsNone(self.reason())
        self.assertEqual(self.places(cwd=str(self.base / "tmp" / "lab")), ["`try.py` on `main`"])

    def test_silent_while_agents_are_at_work_and_during_a_merge(self) -> None:
        self.git("switch", "-q", "-c", "coupon")
        self.commit_by_hand("cart.py", "Coupon", seconds_ago=60)
        self.git("switch", "-q", "main")
        self.commit_by_hand("cart.py", "Tax", seconds_ago=60)
        self.write("tax.py")
        for kind in ("subagent", "workflow"):
            self.assertIsNone(self.reason(background_tasks=[{"id": "b1", "type": kind}]), kind)
        for command in ("merge", "rebase"):
            subprocess.run(["git", command, "-q", "coupon"], cwd=self.root, env={**self.env, **IDENTITY},
                           capture_output=True)
            self.assertIsNone(self.reason(), command)
            self.git(command, "--abort")
        self.assertIsNotNone(self.reason(background_tasks=[{"id": "b1", "type": "shell"}], session_crons=[{"id": "c1"}]))

    def test_silent_outside_a_repository_and_while_turned_off(self) -> None:
        self.write("../notes.md")
        self.assertIsNone(self.reason())
        self.write("cart.py")
        choose(self.root, "commits", "off")
        self.assertIsNone(self.reason())


if __name__ == "__main__":
    unittest.main()
