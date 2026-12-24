"""The agent's own branch of the vault, and the user's copying from it, through the web app's API. Run with `python3 -m unittest`."""

from __future__ import annotations

import os as _os
import tempfile as _tempfile

# No test reaches the user's embedding server or model: kulmine's cache points to an empty folder.
_CACHE = _tempfile.TemporaryDirectory()
_os.environ["KULMINE_CACHE"] = _CACHE.name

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

    def ai_commit(self, agent_vault: Path, note: str, note_text: str, subject: str) -> str:
        (agent_vault / note).parent.mkdir(parents=True, exist_ok=True)
        (agent_vault / note).write_text(note_text)
        run_git(agent_vault, "add", "-A")
        run_git(agent_vault, "commit", "-q", "-m", subject)
        return run_git(agent_vault, "rev-parse", "HEAD").strip()

    def test_the_agent_keeps_one_branch_beside_the_vault(self) -> None:
        opened = ai_copy.open_copy(self.vault)
        agent_vault = Path(opened["copy"])
        self.assertEqual((opened["branch"], agent_vault), ("ai", self.vault.parent / "Notes-ai"))
        self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "---\nsummary: Risk-adjusted return.\n---\nReturn over "
                       "volatility.", "Summarize the Sharpe ratio")
        self.assertEqual(ai_copy.open_copy(self.vault)["copy"], str(agent_vault))
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual(status, 200)
        [branch] = ai_state["branches"]
        self.assertEqual((branch["branch"], branch["n_of_files"], branch["checked_out"]), ("ai", 1, True))
        self.assertEqual([commit["subject"] for commit in branch["commits"]], ["Summarize the Sharpe ratio"])
        self.assertEqual("Return over volatility.", (self.vault / "Finance/Quant/Sharpe ratio.md").read_text())

    def test_opening_the_copy_brings_in_the_users_notes_and_the_users_line_wins(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        self.ai_commit(agent_vault, "lessons/finance/Leverage.md", "Size before you lever.", "Learn about leverage")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's text.")
        (self.vault / "Finance/Kelly.md").write_text("Bet sizing.")
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "User edits")
        ai_copy.open_copy(self.vault)
        self.assertEqual((agent_vault / "Finance/Quant/Sharpe ratio.md").read_text(), "The user's text.")
        self.assertEqual((agent_vault / "Finance/Kelly.md").read_text(), "Bet sizing.")
        self.assertEqual((agent_vault / "lessons/finance/Leverage.md").read_text(), "Size before you lever.")
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual([commit["subject"] for commit in ai_state["branches"][0]["commits"]],
                         ["Learn about leverage"])
        status, files = self.get_json("/api/vault/ai/diff?branch=ai")
        self.assertEqual([file["path"] for file in files["files"]], ["lessons/finance/Leverage.md"])

    def test_the_users_unsaved_notes_reach_the_agents_branch_and_stay_unsaved(self) -> None:
        import vault  # noqa: PLC0415

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        (self.vault / "Finance/Draft.md").write_text("A draft on drawdowns.")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("Return over volatility, annualized.")
        head = run_git(self.vault, "rev-parse", "HEAD")
        ai_copy.open_copy(self.vault)
        self.assertEqual((agent_vault / "Finance/Draft.md").read_text(), "A draft on drawdowns.")
        self.assertEqual((agent_vault / "Finance/Quant/Sharpe ratio.md").read_text(),
                         "Return over volatility, annualized.")
        self.assertEqual(run_git(self.vault, "rev-parse", "HEAD"), head)
        self.assertEqual(sorted(run_git(self.vault, "status", "--porcelain").replace('"', "").splitlines()),
                         [" M Finance/Quant/Sharpe ratio.md", "?? Finance/Draft.md"])
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual((ai_state["branches"][0]["commits"], ai_state["branches"][0]["n_of_files"]), ([], 0))
        self.assertEqual(vault.search(self.vault, "draft on drawdowns", agents=True), [])

    def test_the_user_copies_one_commit_and_the_agent_keeps_its_branch(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        first = self.ai_commit(agent_vault, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "Return over [[Volatility]].", "Link the volatility note")
        status, files = self.get_json("/api/vault/ai/diff?branch=ai")
        self.assertEqual(sorted(file["path"] for file in files["files"]),
                         ["Finance/Quant/Sharpe ratio.md", "Finance/Volatility.md"])
        status, one_note = self.get_json("/api/vault/ai/diff?branch=ai&file=Finance/Volatility.md")
        self.assertIn("+Spread of returns.", one_note["patch"])
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai", "commits": [first]})
        self.assertEqual(status, 200, ai_state)
        self.assertEqual((self.vault / "Finance/Volatility.md").read_text(), "Spread of returns.")
        self.assertEqual([commit["subject"] for commit in ai_state["branches"][0]["commits"]],
                         ["Link the volatility note"])
        self.assertEqual(self.post("/api/vault/ai/merge", {"branch": "ai"})[0], 400)
        self.assertEqual([merge["subject"] for merge in ai_state["merges"]], ["Write the volatility note"])

    def test_the_user_undoes_a_copied_change(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        first = self.ai_commit(agent_vault, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai", "commits": [first]})
        status, ai_state = self.post("/api/vault/ai/revert", {"commit": ai_state["merges"][0]["commit"]})
        self.assertEqual(status, 200, ai_state)
        self.assertFalse((self.vault / "Finance/Volatility.md").exists())
        self.assertTrue(ai_state["merges"][0]["reverted"])
        self.assertEqual(self.post("/api/vault/ai/revert", {"commit": ai_state["merges"][0]["commit"]})[0], 400)
        self.assertTrue((agent_vault / "Finance/Volatility.md").exists())

    def test_a_copy_that_conflicts_with_the_users_edit_leaves_the_vault_as_it_was(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        rewrite = self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's text.")
        run_git(self.vault, "commit", "-q", "-am", "User edit")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai", "commits": [rewrite]})
        self.assertEqual(status, 200)
        self.assertIn("change the same lines of Finance/Quant/Sharpe ratio.md", ai_state["refused"])
        self.assertIn("redo the change", ai_state["refused"])
        self.assertNotIn("git add", ai_state["refused"])
        self.assertEqual((self.vault / "Finance/Quant/Sharpe ratio.md").read_text(), "The user's text.")
        self.assertEqual(run_git(self.vault, "status", "--porcelain"), "")

    def test_a_copy_over_an_unsaved_edit_asks_to_commit_it_first(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        rewrite = self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's unsaved text.")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai", "commits": [rewrite]})
        self.assertEqual(status, 200)
        self.assertIn("after the last commit of your vault (Finance/Quant/Sharpe ratio.md)", ai_state["refused"])
        self.assertEqual((self.vault / "Finance/Quant/Sharpe ratio.md").read_text(), "The user's unsaved text.")

    def test_a_refused_commit_takes_back_the_commits_copied_before_it(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        first = self.ai_commit(agent_vault, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        second = self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "The AI's text.", "Rewrite the Sharpe note")
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("The user's text.")
        run_git(self.vault, "commit", "-q", "-am", "User edit")
        head = run_git(self.vault, "rev-parse", "HEAD")
        status, ai_state = self.post("/api/vault/ai/merge", {"branch": "ai", "commits": [first, second]})
        self.assertIn('The change "Rewrite the Sharpe note"', ai_state["refused"])
        self.assertEqual(run_git(self.vault, "rev-parse", "HEAD"), head)
        self.assertFalse((self.vault / "Finance/Volatility.md").exists())

    def test_a_copy_left_on_an_old_topic_branch_keeps_its_work(self) -> None:
        agent_vault = self.vault.parent / "Notes-ai"
        run_git(self.vault, "worktree", "add", "-q", "-b", "ai/lint", str(agent_vault), "main")
        self.ai_commit(agent_vault, "Finance/Volatility.md", "Spread of returns.", "Write the volatility note")
        self.assertEqual(ai_copy.open_copy(self.vault)["branch"], "ai")
        self.assertEqual(run_git(agent_vault, "branch", "--show-current").strip(), "ai")
        self.assertEqual((agent_vault / "Finance/Volatility.md").read_text(), "Spread of returns.")

    def test_the_agents_search_finds_only_the_notes_it_wrote_or_changed(self) -> None:
        import vault  # noqa: PLC0415

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "lessons/finance/Sharpe ratio pitfalls.md", "The Sharpe ratio hides tail risk: check "
                       "the drawdown of the returns too.", "Learn about the Sharpe ratio")
        self.ai_commit(agent_vault, "lessons/web/3D on websites.md", "Keep 3D to products the visitor turns around: it "
                       "delays the booking.", "Learn about 3D on websites")
        found = [match["path"] for match in vault.search(self.vault, "sharpe ratio of my returns", agents=True)]
        self.assertEqual(found, ["lessons/finance/Sharpe ratio pitfalls.md"])
        found = [match["path"] for match in vault.search(self.vault, "make me a 3D website", agents=True)]
        self.assertEqual(found, ["lessons/web/3D on websites.md"])

    def test_a_session_searches_the_agents_notes_from_the_command_line(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "design/Motion of an interface.md", "Enter with ease-out, exit 20 % faster.",
                       "Add the motion rules")
        import contextlib  # noqa: PLC0415
        import io  # noqa: PLC0415

        import vault  # noqa: PLC0415

        captured_stdout = io.StringIO()
        with contextlib.redirect_stdout(captured_stdout):
            vault.main(["search", "--agents", "motion", "of", "an", "interface"])
        self.assertEqual(captured_stdout.getvalue().split("\n")[0], str(agent_vault / "design/Motion of an interface.md"))

    def test_the_embedding_server_ranks_the_agents_notes_by_meaning(self) -> None:
        import semantic  # noqa: PLC0415

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "lessons/web/Immersive intros.md", "Skip an immersive intro before the booking "
                       "form.", "Learn about immersive intros")

        def embed(texts: list[str]) -> list[list[float]]:
            """A stand-in model: a text is close to another when both speak of booking."""
            return [[1.0, 0.0] if "book" in text.casefold() else [0.0, 1.0] for text in texts]

        indexes = semantic.Indexes(self.vault, embed)
        agent_answer = indexes.answer({"query": "a site where people book a table", "n": 1, "index": "ai"})
        self.assertEqual(agent_answer, {"index": "ai", "matches": [
            {"path": "lessons/web/Immersive intros.md", "similarity": 1.0}]})
        vault_matches = indexes.answer({"query": "a site where people book a table", "n": 5})
        self.assertNotIn("lessons/web/Immersive intros.md", [match["path"] for match in vault_matches])

    def test_the_agents_edits_to_unsaved_notes_survive_the_next_sync(self) -> None:
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("Return over volatility, annualized.")
        (self.vault / "Finance/Draft.md").write_text("A draft.")
        (self.vault / "Finance/Typo.md").write_text("A note to rename.")
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "Finance/Draft.md", "A draft, extended by the agent.", "Extend the draft")
        run_git(agent_vault, "mv", "Finance/Typo.md", "Finance/Renamed.md")
        run_git(agent_vault, "commit", "-q", "-m", "Rename a note")
        ai_copy.open_copy(self.vault)
        self.assertEqual((agent_vault / "Finance/Draft.md").read_text(), "A draft, extended by the agent.")
        self.assertFalse((agent_vault / "Finance/Typo.md").exists())
        (self.vault / "Finance/Quant/Sharpe ratio.md").write_text("Return over volatility, by the user again.")
        ai_copy.open_copy(self.vault)
        self.assertEqual((agent_vault / "Finance/Quant/Sharpe ratio.md").read_text(),
                         "Return over volatility, by the user again.")
        self.assertEqual((agent_vault / "Finance/Draft.md").read_text(), "A draft, extended by the agent.")
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "Save my notes")
        ai_copy.open_copy(self.vault)
        self.assertEqual((agent_vault / "Finance/Draft.md").read_text(), "A draft, extended by the agent.")
        self.assertFalse((agent_vault / "Finance/Typo.md").exists())
        self.assertEqual(sorted(ai_copy.agent_notes(self.vault)), ["Finance/Draft.md"])

    def test_the_users_unsaved_deletion_wins_over_the_agents_edit(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "Finance/Quant/Sharpe ratio.md", "Extended by the agent.", "Extend Sharpe")
        (self.vault / "Finance/Quant/Sharpe ratio.md").unlink()
        ai_copy.open_copy(self.vault)
        self.assertFalse((agent_vault / "Finance/Quant/Sharpe ratio.md").exists())
        self.assertEqual(run_git(agent_vault, "status", "--porcelain"), "")
        ai_copy.open_copy(self.vault)

    def test_excluded_folders_stay_out_of_the_agents_branch(self) -> None:
        import vault  # noqa: PLC0415

        (self.vault / "Health").mkdir()
        (self.vault / "Health/Checkup.md").write_text("Blood pressure readings.")
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "Add health notes")
        (self.vault / "Health/Diary.md").write_text("A private diary entry.")
        vault.save_excluded(self.vault, ["Health"])
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.assertFalse((agent_vault / "Health").exists())
        self.assertNotIn("Health/Diary.md", run_git(self.vault, "log", "--name-only", "--format=", "ai"))
        self.assertEqual(ai_copy.agent_notes(self.vault), set())
        self.assertEqual(run_git(self.vault, "status", "--porcelain").replace('"', "").count("Health"), 1)

    def test_a_folder_included_again_shows_the_agents_changes_in_it(self) -> None:
        import vault  # noqa: PLC0415

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        run_git(agent_vault, "mv", "Finance/Quant/Sharpe ratio.md", "Finance/Quant/Sharpe.md")
        run_git(agent_vault, "commit", "-q", "-m", "Rename the Sharpe note")
        vault.save_excluded(self.vault, ["Finance"])
        ai_copy.open_copy(self.vault)
        vault.save_excluded(self.vault, [])
        changed_paths = [file["path"] for file in ai_copy.changed_files(self.vault, "ai")]
        self.assertEqual(changed_paths, ["Finance/Quant/Sharpe ratio.md", "Finance/Quant/Sharpe.md"])

    def test_a_note_the_agent_only_moved_is_not_its_own(self) -> None:
        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        (agent_vault / "Finance/Ratios").mkdir(parents=True)
        run_git(agent_vault, "mv", "Finance/Quant/Sharpe ratio.md", "Finance/Ratios/Sharpe ratio.md")
        run_git(agent_vault, "commit", "-q", "-m", "Move the Sharpe note")
        self.ai_commit(agent_vault, "lessons/finance/Leverage.md", "Size before you lever.", "Learn about leverage")
        self.assertEqual(ai_copy.agent_notes(self.vault), {"lessons/finance/Leverage.md"})

    def test_a_note_with_an_accent_keeps_its_name(self) -> None:
        import vault  # noqa: PLC0415

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "lessons/web/Scene 3D in un sito di un'attività.md", "Una scena 3D ritarda la "
                       "prenotazione.", "Learn about 3D scenes")
        status, files = self.get_json("/api/vault/ai/diff?branch=ai")
        self.assertEqual([file["path"] for file in files["files"]], ["lessons/web/Scene 3D in un sito di un'attività.md"])
        found_paths = [match["path"] for match in vault.search(self.vault, "un sito 3D per la mia attività", agents=True)]
        self.assertEqual(found_paths, ["lessons/web/Scene 3D in un sito di un'attività.md"])
        self.assertNotIn("without_summary", vault.lint(agent_vault, summaries=False))

    def test_the_embedding_server_indexes_only_the_agents_own_notes(self) -> None:
        import semantic  # noqa: PLC0415

        embedded_texts: list[str] = []

        def embed(texts: list[str]) -> list[list[float]]:
            embedded_texts.extend(texts)
            return [[1.0, 0.0] for _ in texts]

        agent_vault = Path(ai_copy.open_copy(self.vault)["copy"])
        self.ai_commit(agent_vault, "lessons/finance/Leverage.md", "Size before you lever.", "Learn about leverage")
        semantic.Indexes(self.vault, embed)
        self.assertEqual(sum("Size before you lever." in text for text in embedded_texts), 1)
        self.assertEqual(sum("Return over volatility." in text for text in embedded_texts), 1)

    def test_requests_outside_the_agents_branch_are_refused(self) -> None:
        self.assertEqual(self.post("/api/vault/ai/merge", {"branch": "main", "commits": ["HEAD"]})[0], 400)
        self.assertEqual(self.post("/api/vault/ai/revert", {"commit": "HEAD"})[0], 400)
        self.assertEqual(self.get_json("/api/vault/ai/diff?branch=main")[0], 400)

    def test_a_vault_without_git_says_so(self) -> None:
        subprocess.run(["rm", "-rf", str(self.vault / ".git")], check=True)
        status, ai_state = self.get_json("/api/vault/ai")
        self.assertEqual((status, ai_state["repository"]), (200, False))
        with self.assertRaises(ai_copy.Invalid):
            ai_copy.open_copy(self.vault)

    def get_json(self, path: str) -> tuple[int, dict]:
        import json  # noqa: PLC0415

        status, body_text = self.get(path)
        return status, json.loads(body_text)


if __name__ == "__main__":
    unittest.main()
