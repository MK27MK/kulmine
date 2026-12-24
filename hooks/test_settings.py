#!/usr/bin/env python3
"""The parts of kulmine a project turns on and off: its choices, their defaults, and the hooks they stop. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
import settings  # noqa: E402

SWITCHES = {setting.switch for setting in settings.SETTINGS if setting.switch}
FILES = {file for setting in settings.SETTINGS for file in setting.files}.union(*settings.FILES_BY_SWITCH.values())
TWO_QUESTIONS = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion",
                 "tool_input": {"questions": [{"question": "Which plan?"}, {"question": "Which price?"}]}}


class Project(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        (self.root / "src").mkdir(parents=True)
        self.config = self.root / ".kulmine" / "config.json"
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for switch in SWITCHES:
            os.environ.pop(switch, None)

    def write_config(self, text: str) -> None:
        self.config.parent.mkdir(exist_ok=True)
        self.config.write_text(text, encoding="utf-8")


class Choices(Project):
    def test_a_project_without_choices_takes_every_default(self) -> None:
        for setting in settings.SETTINGS:
            self.assertEqual(settings.chosen(setting.key, self.root), setting.default)
            self.assertIn(setting.default, setting.options)

    def test_a_choice_reaches_the_subfolders_and_keeps_the_rest_of_the_file(self) -> None:
        self.write_config('{"language": "it", "tracker": {"kind": "linear", "team": "SHOP"}}')
        settings.choose(self.root / "src", "verification", "off")
        self.assertFalse(settings.is_on("verification", self.root / "src"))
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {
            "language": "it", "tracker": {"kind": "linear", "team": "SHOP"}, "settings": {"verification": "off"}})

    def test_the_default_leaves_the_file(self) -> None:
        settings.choose(self.root, "solutions", "mvp")
        settings.choose(self.root, "reply_checks", "off")
        settings.choose(self.root, "solutions", "long-term")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {"settings": {"reply_checks": "off"}})
        settings.choose(self.root, "reply_checks", "on")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {})

    def test_a_choice_no_setting_offers_is_refused(self) -> None:
        for key, option in (("verification", "sometimes"), ("telemetry", "on")):
            with self.assertRaises(settings.Invalid):
                settings.choose(self.root, key, option)
        self.assertFalse(self.config.exists())

    def test_an_unreadable_file_gives_the_defaults_and_is_never_overwritten(self) -> None:
        for broken in ("{", "[]"):
            self.write_config(broken)
            self.assertEqual(settings.chosen("verification", self.root), "auto")
            with self.assertRaises(settings.Invalid):
                settings.choose(self.root, "verification", "off")
            self.assertEqual(self.config.read_text(encoding="utf-8"), broken)

    def test_an_unknown_option_in_the_file_gives_the_default(self) -> None:
        for choices in ('"off"', '{"verification": "sometimes"}', '{"verification": ["off"]}'):
            self.write_config(f'{{"settings": {choices}}}')
            self.assertEqual(settings.chosen("verification", self.root), "auto")

    def test_the_environment_switch_wins_over_the_file(self) -> None:
        settings.choose(self.root, "verification", "always")
        os.environ["KULMINE_VERIFY"] = "off"
        self.assertEqual(settings.chosen("verification", self.root), "off")
        snapshot = settings.snapshot(self.root)
        verification = next(setting for layer in snapshot["layers"] for setting in layer["settings"]
                            if setting["key"] == "verification")
        self.assertEqual((verification["choice"], verification["switch"]), ("always", "KULMINE_VERIFY"))


class HooksOff(Project):
    def is_denied(self, **environment: str) -> bool:
        completed = subprocess.run([sys.executable, str(HOOKS / "run_hook.py"), "chat/limit_questions.py"],
                                   input=json.dumps(TWO_QUESTIONS), capture_output=True, text=True, check=True,
                                   cwd=self.root / "src", env={**os.environ, **environment})
        return bool(completed.stdout)

    def test_a_hook_runs_until_the_project_turns_its_part_off(self) -> None:
        self.assertTrue(self.is_denied())
        settings.choose(self.root, "reply_checks", "off")
        self.assertFalse(self.is_denied())
        settings.choose(self.root, "reply_checks", "on")
        self.assertTrue(self.is_denied())
        self.assertFalse(self.is_denied(KULMINE_STYLE="off"))

    def test_every_file_a_switch_turns_off_exists(self) -> None:
        for file in FILES:
            self.assertTrue((HOOKS.parent / file).is_file(), file)

    def test_every_hook_a_switch_turns_off_is_registered(self) -> None:
        registered = "".join((HOOKS / file).read_text(encoding="utf-8")
                             for file in ("hooks.json", "modules.tsx", "stop/end_turn.py"))
        for file in FILES:
            if file.startswith("hooks/"):
                self.assertIn(file.partition("/")[2].partition(".tsx")[0], registered)

    def test_the_switch_of_the_checks_turns_every_guide_off(self) -> None:
        guides = {str(guide.relative_to(HOOKS.parent)) for guide in (HOOKS.parent / "rules").rglob("*.md")}
        self.assertEqual({guide for guide in guides if settings.is_file_off(guide, self.root)}, set())
        os.environ["KULMINE_STYLE"] = "off"
        self.assertEqual({guide for guide in guides if not settings.is_file_off(guide, self.root)}, set())


if __name__ == "__main__":
    unittest.main()
