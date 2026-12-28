"""The greeting at the start of a session, with a temporary home folder. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]


class Greeting(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.config = self.home / "config" / "config.json"
        self.shop = self.new_project("shop")
        self.environment = {**os.environ, "HOME": str(self.home), "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
                            "CLAUDE_PLUGIN_DATA": str(self.home / "data"), "KULMINE_APP_HOME": str(self.home / "app"),
                            "KULMINE_CONFIG_HOME": str(self.config.parent)}
        for switch in ("KULMINE_VERIFY", "KULMINE_HOOKS", "CLAUDE_CODE_REMOTE"):
            self.environment.pop(switch, None)

    def new_project(self, name: str) -> Path:
        project = self.home / name
        subprocess.run(["git", "init", "-q", str(project)], check=True)
        return project

    def greeting(self, folder: Path | None = None, source: str = "startup", **event_fields: str) -> str | None:
        """The message a session that starts in `folder` shows to the user."""
        event = {"hook_event_name": "SessionStart", "source": source, "cwd": str(folder or self.shop), **event_fields}
        completed = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "run_hook.py"), "greeting/greet_user.py"],
                                   input=json.dumps(event), cwd=folder or self.shop, env=self.environment,
                                   capture_output=True, text=True, check=True)
        return json.loads(completed.stdout)["systemMessage"] if completed.stdout else None

    def skip(self, *steps: str) -> None:
        for step in steps:
            subprocess.run([sys.executable, str(PLUGIN / "app" / "setup.py"), "skip", step], cwd=self.shop,
                           env=self.environment, capture_output=True, check=True)

    def test_each_project_gets_one_greeting(self) -> None:
        self.assertEqual(self.greeting(), "kulmine is on in shop. Claude checks its work before you see it, and builds on your "
                                          "project's direction, your notes and your issues once you set them up. 3 steps remain, "
                                          "and the first one, \"Prepare the project\", is above the prompt. You can also type "
                                          "/kulmine:config.")
        self.assertIsNone(self.greeting())
        self.assertIn("on in blog", self.greeting(self.new_project("blog")))

    def test_a_worktree_belongs_to_the_greeted_project(self) -> None:
        self.greeting()
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
        subprocess.run(["git", *identity, "commit", "-q", "--allow-empty", "-m", "start"], cwd=self.shop, check=True)
        subprocess.run(["git", "worktree", "add", "-q", str(self.home / "export")], cwd=self.shop, check=True)
        self.assertIsNone(self.greeting(self.home / "export"))

    def test_the_greeting_keeps_the_other_choices_of_the_user(self) -> None:
        self.skip("kb")
        self.greeting()
        self.assertEqual(json.loads(self.config.read_text()),
                         {"setup": {"skipped": ["kb"], "greeted_projects": [str(self.shop)]}})

    def test_the_last_step_is_named_alone(self) -> None:
        self.skip("project", "kb")
        self.assertIn("One step remains, \"Connect Linear\", above the prompt.", self.greeting())

    def test_a_project_without_a_step_left_gets_no_greeting(self) -> None:
        self.skip("project", "kb", "linear")
        self.assertIsNone(self.greeting())

    def test_only_a_new_session_of_the_user_greets(self) -> None:
        for source in ("resume", "clear", "compact", "fork"):
            self.assertIsNone(self.greeting(source=source), source)
        self.assertIsNone(self.greeting(agent_id="a1"))
        self.environment["CLAUDE_CODE_REMOTE"] = "true"
        self.assertIsNone(self.greeting())
        self.assertFalse(self.config.exists())
        del self.environment["CLAUDE_CODE_REMOTE"]
        self.assertIsNotNone(self.greeting())

    def test_a_folder_outside_a_repository_gets_no_greeting(self) -> None:
        self.assertIsNone(self.greeting(self.home))

    def test_a_config_no_greeting_can_enter_stays_as_it_is(self) -> None:
        self.config.parent.mkdir()
        self.config.write_text("{")
        self.assertIsNone(self.greeting())
        self.assertEqual(self.config.read_text(), "{")


if __name__ == "__main__":
    unittest.main()
