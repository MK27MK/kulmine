"""The content of the row above the prompt, in a throwaway repository. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]


class RowState(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.repository = self.home / "shop"
        self.page = self.repository / ".kulmine" / "pages" / "plan" / "cart.html"
        self.page.parent.mkdir(parents=True)
        self.page.write_text("<title>Cart</title>")
        subprocess.run(["git", "init", "-q", str(self.repository)], check=True)
        self.environment = {**os.environ, "HOME": str(self.home), "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
                            "CLAUDE_PLUGIN_DATA": str(self.home / "data"), "KULMINE_APP_HOME": str(self.home / "app"),
                            "KULMINE_CONFIG_HOME": str(self.home / "config")}
        for switch in ("CLAUDE_CODE_REMOTE",):
            self.environment.pop(switch, None)

    def run_python(self, script: str, *arguments: str, folder: Path | None = None) -> str:
        return subprocess.run([sys.executable, str(PLUGIN / script), *arguments], cwd=folder or self.repository,
                              env=self.environment, capture_output=True, text=True, check=True).stdout.strip()

    def interface_state(self, folder: Path | None = None) -> dict:
        return json.loads(self.run_python("hooks/run_hook.py", "row/row_state.py", folder=folder))

    def row_state(self, folder: Path | None = None) -> dict | None:
        return self.interface_state(folder)["row"]

    def disable(self, *keys: str) -> None:
        (self.repository / ".kulmine" / "config.json").write_text(json.dumps({"settings": dict.fromkeys(keys, "off")}))

    def comment_on(self, page: Path) -> str:
        """The user's comment on a page; returns its id."""
        return self.run_python("app/page_data.py", "put", str(page), "comments", "-", json.dumps({"text": "Why?"}))

    def test_a_comment_on_a_page_counts_until_the_agent_answers_it(self) -> None:
        self.assertEqual(self.row_state()["nOfComments"], {"pages": 0, "context": 0, "glossary": 0, "sessions": 0})
        comment_id = self.comment_on(self.page)
        self.assertEqual(self.row_state()["nOfComments"]["pages"], 1)
        self.run_python("app/corrections.py", "answer", f"page:{comment_id}", "Because.")
        self.assertEqual(self.row_state()["nOfComments"]["pages"], 0)

    def test_a_comment_on_another_project_does_not_count(self) -> None:
        other_page = self.home / "blog" / ".kulmine" / "pages" / "plan" / "post.html"
        other_page.parent.mkdir(parents=True)
        other_page.write_text("<title>Post</title>")
        self.comment_on(other_page)
        self.assertEqual(self.row_state()["nOfComments"]["pages"], 0)

    def test_the_open_comments_of_the_user_count_on_the_context_screen_and_in_the_glossary(self) -> None:
        def comments_on(**place: str) -> list[dict]:
            return [{"id": comment_id, **place, "by": by, "text": "Why?", "at": "2026-12-01T10:00:00Z", "resolved": is_resolved}
                    for comment_id, by, is_resolved in (("1", "user", False), ("2", "user", True), ("3", "agent", False))]

        (self.repository / ".kulmine" / "approvals.json").write_text(json.dumps({
            "files": {}, "comments": comments_on(path="README.md", key="Shop"),
            "glossary": {"approved": {}, "comments": comments_on(term="Order")}}))
        self.assertEqual(self.row_state()["nOfComments"], {"pages": 0, "context": 1, "glossary": 1, "sessions": 0})

    def test_a_session_comment_counts_until_answered_and_its_answer_shows_until_read(self) -> None:
        self.environment["CLAUDE_CODE_SESSION_ID"] = "s1"
        comment = {"quote": "The tests pass.", "text": "-- Which ones?"}
        comment_id = subprocess.run([sys.executable, str(PLUGIN / "app/session_comments.py"), "add"], input=json.dumps(comment),
                                    cwd=self.repository, env=self.environment, capture_output=True, text=True,
                                    check=True).stdout.strip()
        self.assertEqual((self.row_state()["nOfComments"]["sessions"], self.row_state()["answers"]), (1, []))
        self.run_python("app/corrections.py", "answer", f"session:{comment_id}", "The cart's.")
        row_state = self.row_state()
        self.assertEqual(row_state["nOfComments"]["sessions"], 0)
        self.assertEqual(row_state["answers"], [{"id": comment_id, "quote": "The tests pass.", "comment": "-- Which ones?",
                                                 "answer": "The cart's."}])
        self.run_python("app/session_comments.py", "mark-read", comment_id)
        self.assertEqual(self.row_state()["answers"], [])

    def test_the_row_proposes_the_steps_of_the_setup_one_at_a_time(self) -> None:
        first_step = self.row_state()["nextStep"]
        self.assertEqual(set(first_step), {"key", "words", "screen", "request", "reason", "nOfStepsLeft"})
        self.assertEqual((first_step["words"], first_step["request"], first_step["screen"], first_step["nOfStepsLeft"]),
                         ("Prepare the project", "/kulmine:config project", "", 3))
        self.run_python("app/setup.py", "skip", "project")
        second_step = self.row_state()["nextStep"]
        self.assertEqual((second_step["key"], second_step["request"], second_step["screen"], second_step["nOfStepsLeft"]),
                         ("kb", "", "/kb#settings", 2))
        self.run_python("app/setup.py", "skip", "kb")
        self.run_python("app/setup.py", "skip", "linear")
        self.assertIsNone(self.row_state()["nextStep"])
        self.run_python("app/setup.py", "restore", "kb")
        self.assertEqual(self.row_state()["nextStep"]["key"], "kb")

    def test_the_row_gives_a_reason_for_a_part_after_the_steps_until_the_user_declines_it(self) -> None:
        (self.repository / "login.py").write_text("PASSWORD_LENGTH = 12\n")
        for step_key in ("project", "kb", "linear"):
            self.assertEqual(self.row_state()["nextStep"]["reason"], "")
            self.run_python("app/setup.py", "skip", step_key)
        self.assertEqual(self.row_state()["nextStep"], {
            "key": "security", "words": "Write SECURITY.md", "screen": "", "request": "/kulmine:config security",
            "reason": "login.py deals with sign-ins, passwords or payments.", "nOfStepsLeft": 0})
        self.run_python("app/setup.py", "skip", "security")
        self.assertIsNone(self.row_state()["nextStep"])

    def test_a_cloud_session_proposes_only_the_step_the_agent_carries_out(self) -> None:
        self.environment["CLAUDE_CODE_REMOTE"] = "true"
        only_step = self.row_state()["nextStep"]
        self.assertEqual((only_step["key"], only_step["nOfStepsLeft"]), ("project", 1))
        self.run_python("app/setup.py", "skip", "project")
        self.assertIsNone(self.row_state()["nextStep"])

    def test_a_configuration_with_a_mistake_leaves_the_rest_of_the_row(self) -> None:
        self.comment_on(self.page)
        for config_text in ("{", "[]", '{"tracker": {"kind": "linear", "team": 3, "workspace": ["shop"]}}'):
            (self.repository / ".kulmine" / "config.json").write_text(config_text)
            with self.subTest(config_text):
                row_state = self.row_state()
                self.assertEqual(row_state["nOfComments"]["pages"], 1)
        (self.repository / ".kulmine" / "config.json").write_text("{")
        self.assertIsNone(self.row_state()["nextStep"])

    def test_the_row_offers_the_settings_whose_guide_is_on(self) -> None:
        options = {setting["key"]: setting["option"] for setting in self.row_state()["settings"]}
        self.assertEqual(options, {"manual_steps": "adaptive", "work_place": "branch"})
        self.run_python("bin/kulmine", "settings", "work_place", "main")
        work_place = self.row_state()["settings"][1]
        self.assertEqual((work_place["name"], work_place["option"]), ("Work on", "main"))
        self.assertEqual([option["label"] for option in work_place["options"]], ["Branch", "Worktree", "Main"])
        self.disable("commits")
        self.assertEqual([setting["key"] for setting in self.row_state()["settings"]], ["manual_steps"])
        self.disable("hooks/row/show_row.tsx")
        self.assertEqual(self.row_state()["settings"], [])

    def test_a_folder_outside_a_repository_has_no_row(self) -> None:
        self.assertEqual(self.interface_state(self.home), {"disabledModules": [], "row": None})

    def test_the_interface_learns_the_modules_the_project_disabled(self) -> None:
        self.comment_on(self.page)
        hide, comment, show = "hooks/chat/hide_text_between_tools.tsx", "hooks/row/comment_on_reply.tsx", "hooks/row/show_row.tsx"
        self.disable(hide, "part:corrections")
        state = self.interface_state()
        self.assertEqual((state["disabledModules"], state["row"]["nOfComments"]["pages"]), ([comment, hide], 1))
        self.disable(show)
        state = self.interface_state()
        self.assertEqual((state["disabledModules"], state["row"]["nOfComments"]["pages"], state["row"]["nextStep"]), ([show], 0, None))
        self.disable("all")
        self.assertEqual(self.interface_state(), {"disabledModules": [comment, hide, show], "row": None})


if __name__ == "__main__":
    unittest.main()
