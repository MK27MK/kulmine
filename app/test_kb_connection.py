"""The connection of the user's knowledge base (KB): its folder, its private folders, its git repository and the one on GitHub.
Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb  # noqa: E402
import kb_api  # noqa: E402
import kb_connection  # noqa: E402
from test_ai_copy import run_git  # noqa: E402
from test_webapp import AppCase  # noqa: E402

ADDRESS = "https://github.com/you/notes.git"


class KBConnection(AppCase):
    def setUp(self) -> None:
        super().setUp()
        kb_api._sides_by_kb.clear()
        for note in ("Health/Tests.md", "Work/Taxes 2026/Rent.md", "Work/Suppliers.md"):
            (self.kb / note).parent.mkdir(parents=True, exist_ok=True)
            (self.kb / note).write_text("A note.")
        # A computer without any git setting of its own, and with GitHub in a folder.
        self.github = self.kb.parent / "github"
        run_git(self.kb.parent, "init", "-q", "--bare", "-b", "main", str(self.github / "you" / "notes.git"))
        environment = {"HOME": str(self.kb.parent), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.github}/.insteadOf",
                       "GIT_CONFIG_VALUE_0": "https://github.com/"}
        patch = mock.patch.dict(os.environ, environment)
        patch.start()
        self.addCleanup(patch.stop)

    def state(self) -> dict:
        return json.loads(self.get("/api/kb/state")[1])

    def connect(self, **choices: object) -> tuple[int, dict]:
        return self.post("/api/kb/connect", {"path": str(self.kb), **choices})

    def test_the_form_proposes_the_folders_of_obsidian_with_their_private_ones_marked(self) -> None:
        proposals = json.loads(self.get("/api/kb/known")[1])
        [notes] = proposals["folders"]
        self.assertEqual((notes["path"], notes["n_of_notes"]), (str(self.kb), 4))
        self.assertEqual([(folder["path"], folder["n_of_notes"], folder["is_private"]) for folder in notes["folders"]],
                         [("Finance", 1, False), ("Health", 1, True), ("Work", 2, False), ("Work/Taxes 2026", 1, True)])
        self.assertEqual(proposals["new_folder"], str(self.kb.parent / "Documents" / "Notes"))

    def test_the_form_proposes_the_connected_folder_first_and_once(self) -> None:
        def proposed() -> list[str]:
            return [folder["path"] for folder in json.loads(self.get("/api/kb/known")[1])["folders"]]
        archive = self.kb.parent / "Archive"
        archive.mkdir()
        self.connect(path=str(archive))
        self.assertEqual(proposed(), [str(archive), str(self.kb)])
        self.connect()
        self.assertEqual(proposed(), [str(self.kb)])

    def test_a_typed_path_shows_its_folders_or_the_reason_it_fails(self) -> None:
        self.assertEqual(self.post("/api/kb/look", {"path": f" {self.kb} "})[1]["name"], "Notes")
        for path in ("", "  ", "/nowhere"):
            self.assertEqual(self.post("/api/kb/look", {"path": path})[0], 400, path)
            self.assertEqual(self.post("/api/kb/connect", {"path": path})[0], 400, path)
        self.assertIsNone(kb.connected())

    def test_the_private_folders_are_private_from_the_connection(self) -> None:
        status, snapshot = self.connect(private=["Health"])
        self.assertEqual((status, snapshot["excluded"], snapshot["n_of_notes"]), (200, ["Health"], 3))
        self.assertEqual(self.connect()[1]["excluded"], ["Health"])
        [notes] = json.loads(self.get("/api/kb/known")[1])["folders"]
        self.assertTrue(next(folder for folder in notes["folders"] if folder["path"] == "Health")["is_private"])

    def test_a_new_folder_starts_empty_with_the_backup_on(self) -> None:
        folder = self.kb.parent / "Documents" / "Notes"
        self.assertEqual(self.post("/api/kb/connect", {"path": str(folder), "is_new": True})[0], 200)
        self.assertEqual(kb.connected(), folder)
        self.assertEqual(run_git(folder, "log", "--format=%s").splitlines(), [kb_connection.FIRST_COMMIT])
        self.assertEqual(self.state()["backup"]["minutes"], kb_connection.MINUTES_AT_THE_START)
        status, refusal = self.post("/api/kb/connect", {"path": str(self.kb), "is_new": True})
        self.assertEqual(status, 400)
        self.assertIn("holds files", refusal["error"])

    def test_the_backup_puts_the_notes_under_git_and_the_screen_knows(self) -> None:
        self.connect()
        self.assertFalse(self.state()["is_repository"])
        self.assertEqual(self.post("/api/kb/repository", {})[0], 200)
        state = self.state()
        self.assertTrue(state["is_repository"])
        self.assertEqual((state["backup"]["minutes"], state["backup"]["has_remote"]), (10, False))
        self.assertIn("Health/Tests.md", run_git(self.kb, "ls-files"))
        # A second click changes nothing.
        self.assertEqual(self.post("/api/kb/repository", {})[0], 200)
        self.assertEqual(len(run_git(self.kb, "log", "--format=%h").split()), 1)

    def test_github_takes_the_notes_or_leaves_the_kb_as_it_was(self) -> None:
        self.connect()
        self.post("/api/kb/repository", {})
        for address in ("notes", "https://github.com/you/typo.git"):
            self.assertEqual(self.post("/api/kb/remote", {"address": address})[0], 400, address)
            self.assertEqual(run_git(self.kb, "remote"), "")
        status, backup = self.post("/api/kb/remote", {"address": ADDRESS})
        self.assertEqual((status, backup["has_remote"], backup["error"]), (200, True, ""))
        self.assertEqual(run_git(self.github / "you" / "notes.git", "rev-parse", "main"), run_git(self.kb, "rev-parse", "HEAD"))

    def test_a_repository_with_other_files_is_refused(self) -> None:
        other = self.kb.parent / "other"
        run_git(self.kb.parent, "init", "-q", "-b", "main", str(other))
        run_git(other, "commit", "-q", "--allow-empty", "-m", "Another project")
        run_git(other, "push", "-q", str(self.github / "you" / "notes.git"), "main")
        self.connect()
        self.post("/api/kb/repository", {})
        status, refusal = self.post("/api/kb/remote", {"address": ADDRESS})
        self.assertEqual(status, 400)
        self.assertIn("empty one", refusal["error"])
        self.assertEqual(run_git(self.kb, "remote"), "")

    def test_the_folder_window_gives_the_path_or_nothing(self) -> None:
        def answered(returncode: int, stdout: str = "", stderr: str = "") -> mock._patch:
            return mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], returncode, stdout, stderr))
        with mock.patch.object(sys, "platform", "darwin"):
            with answered(0, "/Users/you/Notes/\n"):
                self.assertEqual(kb_connection.picked_folder(), "/Users/you/Notes/")
            with answered(1, stderr="execution error: User canceled. (-128)"):
                self.assertEqual(kb_connection.picked_folder(), "")
            with answered(1, stderr="execution error: Not allowed. (-1743)"), self.assertRaises(kb.Invalid):
                kb_connection.picked_folder()


if __name__ == "__main__":
    unittest.main()
