"""The AI copy of the vault and the user's review of it, through the web app's API. Run with `python3 -m unittest`."""

from __future__ import annotations

import os as _os
import tempfile as _tempfile

# No test reaches the user's embedding server or model: kulmine's cache points to an empty folder.
_os.environ["KULMINE_CACHE"] = _tempfile.mkdtemp()

import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_copy  # noqa: E402
from test_webapp import AppCase  # noqa: E402

GIT_IDENTITY = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}


def run_git(repository: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True, text=True,
                          env={**_os.environ, **GIT_IDENTITY}).stdout


class AICopy(AppCase):
    def setUp(self) -> None:
        super().setUp()
        _os.environ.update(GIT_IDENTITY)
        run_git(self.vault.parent, "init", "-q", "-b", "main", str(self.vault))
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "Notes")
        self.post("/api/vault/connect", {"path": str(self.vault)})

    def tearDown(self) -> None:
        for name in GIT_IDENTITY:
            _os.environ.pop(name, None)
        super().tearDown()

    def ai_commit(self, copy: Path, note: str, note_text: str, subject: str) -> str:
        (copy / note).parent.mkdir(parents=True, exist_ok=True)
        (copy / note).write_text(note_text)
        run_git(copy, "add", "-A")
        run_git(copy, "commit", "-q", "-m", subject)
        return run_git(copy, "rev-parse", "HEAD").strip()

    def test_the_agent_works_on_a_branch_of_the_ai_copy_beside_the_vault(self) -> None:
        started = ai_copy.start(self.vault, "Summaries of the notes")
        copy = Path(started["copy"])
        self.assertEqual((started["branch"], copy), ("ai/summaries-of-the-notes", self.vault.parent / "Notes-ai"))
        self.ai_commit(copy, "Finance/Quant/Sharpe ratio.md", "---\nsummary: Risk-adjusted return.\n---\nReturn over "
                       "volatility.", "Summarize the Sharpe ratio")
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual(status, 200)
        [branch] = ai_state["branches"]
        self.assertEqual((branch["branch"], branch["n_of_files"], branch["checked_out"]),
                         ("ai/summaries-of-the-notes", 1, True))
        self.assertEqual([commit["subject"] for commit in branch["commits"]], ["Summarize the Sharpe ratio"])
        self.assertEqual("Return over volatility.", (self.vault / "Finance/Quant/Sharpe ratio.md").read_text())

    def test_the_user_reads_a_branch_and_merges_one_commit_then_the_rest(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        first = self.ai_commit(copy, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        self.ai_commit(copy, "Finance/Quant/Sharpe ratio.md", "Return over [[Volatility]].", "Link the volatility note")
        status, files = self.get_json("/api/vault/ai/diff?branch=ai/lint")
        self.assertEqual(sorted(file["path"] for file in files["files"]),
                         ["Finance/Quant/Sharpe ratio.md", "Finance/Volatility.md"])
        status, one_note = self.get_json("/api/vault/ai/diff?branch=ai/lint&file=Finance/Volatility.md")
        self.assertIn("+Spread of returns.", one_note["patch"])
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint", "commits": [first]})
        self.assertEqual(status, 200, ai_state)
        self.assertEqual((self.vault / "Finance/Volatility.md").read_text(), "Spread of returns.")
        self.assertEqual([commit["subject"] for commit in ai_state["branches"][0]["commits"]],
                         ["Link the volatility note"])
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint"})
        self.assertEqual((status, ai_state["branches"]), (200, []))
        self.assertIn("[[Volatility]]", (self.vault / "Finance/Quant/Sharpe ratio.md").read_text())
        self.assertEqual([merge["subject"] for merge in ai_state["merges"]],
                         ["Merge AI changes from ai/lint", "Write the volatility note"])

    def test_the_user_undoes_a_merge_and_discards_a_branch(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        self.ai_commit(copy, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint"})
        status, ai_state = self.post("/api/vault/ai/revert", {"commit": ai_state["merges"][0]["commit"]})
        self.assertEqual(status, 200, ai_state)
        self.assertFalse((self.vault / "Finance/Volatility.md").exists())
        self.assertTrue(ai_state["merges"][0]["reverted"])
        self.assertEqual(self.post("/api/vault/ai/revert", {"commit": ai_state["merges"][0]["commit"]})[0], 400)
        ai_copy.start(self.vault, "rename")
        self.ai_commit(copy, "Finance/Renamed.md", "Moved.", "Rename a note")
        status, ai_state = self.post("/api/vault/ai/discard", {"branch": "ai/rename"})
        self.assertEqual((status, ai_state["branches"]), (200, []))
        self.assertFalse((self.vault / "Finance/Renamed.md").exists())

    def test_a_merge_that_conflicts_with_the_users_edit_leaves_the_vault_as_it_was(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        self.ai_commit(copy, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's text.")
        run_git(self.vault, "commit", "-q", "-am", "User edit")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint"})
        self.assertEqual(status, 200)
        self.assertIn("change the same lines of Finance/Quant/Sharpe ratio.md", ai_state["refused"])
        self.assertIn("Discard the branch", ai_state["refused"])
        self.assertNotIn("git add", ai_state["refused"])
        self.assertEqual([branch["branch"] for branch in ai_state["branches"]], ["ai/lint"])
        self.assertEqual((self.vault / "Finance/Quant/Sharpe ratio.md").read_text(), "The user's text.")
        self.assertEqual(run_git(self.vault, "status", "--porcelain"), "")

    def test_a_merge_over_an_unsaved_edit_asks_to_commit_it_first(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        self.ai_commit(copy, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's unsaved text.")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint"})
        self.assertEqual(status, 200)
        self.assertIn("after the last commit of your vault (Finance/Quant/Sharpe ratio.md)", ai_state["refused"])
        self.assertEqual((self.vault / "Finance/Quant/Sharpe ratio.md").read_text(), "The user's unsaved text.")

    def test_a_partial_merge_leaves_only_the_changes_still_to_merge(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        first = self.ai_commit(copy, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        self.ai_commit(copy, "Finance/Kelly.md", "Bet sizing.", "Write the Kelly note")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint", "commits": [first]})
        self.assertEqual(ai_state["branches"][0]["n_of_files"], 1)
        status, files = self.get_json("/api/vault/ai/diff?branch=ai/lint")
        self.assertEqual([file["path"] for file in files["files"]], ["Finance/Kelly.md"])

    def test_a_refused_commit_takes_back_the_commits_merged_before_it(self) -> None:
        copy = Path(ai_copy.start(self.vault, "lint")["copy"])
        first = self.ai_commit(copy, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        second = self.ai_commit(copy, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's text.")
        run_git(self.vault, "commit", "-q", "-am", "User edit")
        head = run_git(self.vault, "rev-parse", "HEAD")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai/lint", "commits": [first, second]})
        self.assertIn('The change "Rewrite the Sharpe note"', ai_state["refused"])
        self.assertEqual(run_git(self.vault, "rev-parse", "HEAD"), head)
        self.assertFalse((self.vault / "Finance/Volatility.md").exists())

    def test_requests_outside_the_ai_branches_are_refused(self) -> None:
        self.assertEqual(self.post("/api/vault/ai/merge", {"branch": "main"})[0], 400)
        self.assertEqual(self.post("/api/vault/ai/revert", {"commit": "HEAD"})[0], 400)
        self.assertEqual(self.get_json("/api/vault/ai/diff?branch=main")[0], 400)

    def test_a_vault_without_git_says_so(self) -> None:
        subprocess.run(["rm", "-rf", str(self.vault / ".git")], check=True)
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual((status, ai_state["repository"]), (200, False))
        with self.assertRaises(ai_copy.Invalid):
            ai_copy.start(self.vault, "lint")

    def get_json(self, path: str) -> tuple[int, dict]:
        import json  # noqa: PLC0415

        status, body_text = self.get(path)
        return status, json.loads(body_text)


if __name__ == "__main__":
    unittest.main()
