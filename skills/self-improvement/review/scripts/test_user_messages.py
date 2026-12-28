"""user_messages.py on a throwaway shop, with transcripts as Claude Code writes them. Run with
`python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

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

CORRECTIONS = Path(__file__).resolve().parents[4] / "app" / "corrections.py"
DAY = 24 * 3600


class UserMessages(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.base / "shop"
        self.env = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.base / "claude"), "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "KULMINE_APP_HOME": str(self.base / "app"),
                    "KULMINE_CONFIG_HOME": str(self.base / "config")}
        self.git("init", "-q", "-b", "main", str(self.root), folder=self.base)

    def git(self, *arguments: str, folder: Path | None = None) -> None:
        subprocess.run(["git", "-c", "user.name=Ada", "-c", "user.email=ada@example.com", *arguments],
                       cwd=folder or self.root, env=self.env, check=True, capture_output=True)

    def record(self, entry: dict, folder: Path | None = None, session: str = "s1", days_ago: float = 0,
               started_in: Path | None = None) -> None:
        """Add an entry to a session at work in `folder`, which started there or in `started_in`."""
        cwd = folder or self.root
        project = re.sub("[^A-Za-z0-9]", "-", str(started_in or cwd))
        transcript = self.base / "claude" / "projects" / project / f"{session}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        moment = datetime.fromtimestamp(time.time() - days_ago * DAY, timezone.utc).isoformat()
        with transcript.open("a", encoding="utf-8") as transcript_file:
            transcript_file.write(json.dumps({"timestamp": moment, "cwd": str(cwd), **entry}, ensure_ascii=False) + "\n")

    def ask(self, words: str, **place: object) -> None:
        self.record({"type": "user", "message": {"role": "user", "content": words}}, **place)

    def reply(self, words: str, **place: object) -> None:
        self.record({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": words}]}},
                    **place)

    def listed(self, *arguments: str) -> list[dict]:
        """The user's messages as `corrections.py` lists them."""
        completed = subprocess.run([sys.executable, str(CORRECTIONS), *arguments], cwd=self.root, env=self.env,
                                   capture_output=True, text=True)
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))
        return [json.loads(line) for line in completed.stdout.splitlines()]

    def user_words(self, *arguments: str) -> list[str]:
        return [message["user"] for message in self.listed(*arguments)]

    def test_each_message_follows_the_reply_it_answers(self) -> None:
        self.ask("Write the email about the holidays")
        self.reply("The email says that `is_open` turns false.")
        self.ask("Write it for a customer,\nwithout names from the code")
        request, correction = self.listed()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.assertEqual((request["at"][:10], request["place"], request["agent"], request["user"]),
                         (today, "session s1", "", "Write the email about the holidays"))
        self.assertEqual((correction["agent"], correction["user"]),
                         ("The email says that `is_open` turns false.", "Write it for a customer, without names from the code"))

    def test_only_the_whole_list_shows_a_message_marked_as_treated(self) -> None:
        self.ask("Shorter, please")
        self.ask("Now the footer")
        treated_id = self.listed()[0]["id"]
        subprocess.run([sys.executable, str(CORRECTIONS), "done", treated_id], cwd=self.root, env=self.env, check=True,
                       capture_output=True)
        self.assertEqual(self.user_words(), ["Now the footer"])
        self.assertEqual(self.user_words("--all"), ["Shorter, please", "Now the footer"])

    def test_a_message_with_the_words_of_a_comment_on_its_session_shows_as_the_comment_alone(self) -> None:
        self.ask("Name the\nfailed test")
        self.ask("Name the failed test", session="s2")
        subprocess.run([sys.executable, str(CORRECTIONS.with_name("session_comments.py")), "add"], cwd=self.root, check=True,
                       env={**self.env, "CLAUDE_CODE_SESSION_ID": "s1"}, capture_output=True, text=True,
                       input=json.dumps({"quote": "One test fails.", "text": "Name the failed\ntest"}))
        in_other_session, comment = self.listed()
        self.assertEqual((in_other_session["place"], in_other_session["user"]), ("session s2", "Name the failed test"))
        self.assertEqual((comment["place"], comment["quote"]), ("session s1", "One test fails."))

    def test_only_the_users_own_requests_count(self) -> None:
        self.record({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": "a price"}]}})
        self.ask("<command-name>/model</command-name><command-args>opus</command-args>")
        self.ask("The task is over", session="s2")
        self.record({"type": "user", "isMeta": True, "message": {"content": "A note of a hook"}})
        self.record({"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "A scheduled run"}})
        self.record({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Stop at the footer"}})
        self.assertEqual(self.user_words(), ["The task is over", "Stop at the footer"])

    def test_only_the_sessions_of_the_whole_project_count(self) -> None:
        self.git("commit", "-q", "--allow-empty", "-m", "Open the shop")
        worktree, sibling = self.base / "shop-prices", self.base / "shop-old"
        self.git("worktree", "add", "-q", str(worktree))
        for words, place in (("in the shop", {}), ("in a subfolder", {"folder": self.root / "emails"}),
                             ("in a worktree", {"folder": worktree}),
                             ("in a deleted worktree", {"folder": self.root / ".claude" / "worktrees" / "footer"}),
                             ("in the old shop", {"folder": sibling}),
                             ("in the old shop, from here", {"folder": sibling, "started_in": self.root})):
            self.ask(words, **place)
        expected = ["in the shop", "in a subfolder", "in a worktree", "in a deleted worktree"]
        self.assertEqual(self.user_words(), expected)
        self.assertEqual(self.user_words("--root", str(worktree)), expected)

    def test_a_repository_of_somebody_else_in_the_projects_folder_keeps_its_messages(self) -> None:
        client, library = self.root / "clients" / "acme", self.base / "library"
        for repository in (client, library):
            self.git("init", "-q", str(repository), folder=self.base)
        self.git("commit", "-q", "--allow-empty", "-m", "Open the library", folder=library)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(library), "library")
        for words, folder in (("in the shop", self.root), ("in a submodule", self.root / "library"),
                              ("at a client's", client), ("in its deleted worktree", client / ".claude/worktrees/logo")):
            self.ask(words, folder=folder)
        self.assertEqual(self.user_words(), ["in the shop", "in a submodule"])

    def test_a_forked_session_counts_each_message_once(self) -> None:
        message = {"type": "user", "timestamp": datetime.now(timezone.utc).isoformat(), "message": {"content": "Price it"}}
        self.record(message)
        self.record(message, session="s2")
        self.assertEqual(self.user_words(), ["Price it"])

    def test_it_starts_at_the_last_checked_commit_or_a_month_ago(self) -> None:
        for days_ago in (40, 20, 5, 0):
            self.ask(f"{days_ago} days ago", days_ago=days_ago)
        self.assertEqual(self.user_words(), ["20 days ago", "5 days ago", "0 days ago"])
        for days_ago, expected in ((10, ["5 days ago", "0 days ago"]), (90, ["20 days ago", "5 days ago", "0 days ago"])):
            self.env["GIT_COMMITTER_DATE"] = f"{int(time.time() - days_ago * DAY)} +0000"
            self.git("commit", "-q", "--allow-empty", "-m", "Open the shop")
            self.git("update-ref", "refs/kulmine/maintenance", "HEAD")
            self.assertEqual(self.user_words(), expected)
        self.assertEqual(self.user_words("--all"), ["20 days ago", "5 days ago", "0 days ago"])

    def test_an_unreadable_entry_leaves_the_others_visible(self) -> None:
        self.record({"type": "user", "message": None})
        self.record({"type": "assistant", "message": {"content": [{"type": "text"}]}})
        self.ask("Price the teapot in cents")
        self.assertEqual(self.user_words(), ["Price the teapot in cents"])


if __name__ == "__main__":
    unittest.main()
