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

    def test_a_choice_taken_back_leaves_the_file_as_it_was(self) -> None:
        for text in ('{\n    "language": {"tracker": "it"},\n\n    "settings": {"commits": "off"}\n}', '{"language":{"tracker":"it"}}\n',
                     '{\n\t"language": {\n\t\t"tracker": "it"\n\t}\n}\n'):
            self.write_config(text)
            settings.choose(self.root, "verification", "off")
            self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")).pop("settings")["verification"], "off")
            settings.choose(self.root, "verification", "auto")
            self.assertEqual(self.config.read_text(encoding="utf-8"), text)

    def test_a_choice_taken_back_leaves_no_file_where_there_was_none(self) -> None:
        settings.choose(self.root, "verification", "off")
        settings.choose(self.root, "verification", "auto")
        self.assertFalse(self.config.exists())

    def test_the_default_leaves_the_file(self) -> None:
        settings.choose(self.root, "verification", "always")
        settings.choose(self.root, "reply_checks", "off")
        settings.choose(self.root, "verification", "auto")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {"settings": {"reply_checks": "off"}})
        settings.choose(self.root, "reply_checks", "on")
        self.assertEqual(settings.read_config(self.root), {})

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


class ChoicesOfARepository(Project):
    def setUp(self) -> None:
        super().setUp()
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "Start")

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *arguments], cwd=self.root, check=True)

    def test_a_worktree_follows_the_main_checkout_whatever_file_its_branch_holds(self) -> None:
        self.write_config('{"settings": {"verification": "off"}}')
        for branch, commands in (("ignores-the-file", ()),
                                 ("commits-the-file", (("add", ".kulmine"), ("commit", "-qm", "Add the file")))):
            for command in commands:
                self.git(*command)
            for worktree in (self.root / ".claude" / "worktrees" / branch, self.root.parent / f"shop-{branch}"):
                with self.subTest(worktree=str(worktree.relative_to(self.root.parent))):
                    self.git("worktree", "add", "-q", "--detach", str(worktree))
                    settings.choose(self.root, "verification", "always")
                    self.assertEqual(settings.chosen("verification", worktree), "always")
                    settings.choose(worktree, "verification", "off")
                    self.assertEqual(settings.chosen("verification", self.root / "src"), "off")
                    snapshot = settings.snapshot(worktree)
                    self.assertEqual((snapshot["project"], snapshot["file"]), ("shop", str(self.config)))

    def test_an_empty_file_git_tracks_stays(self) -> None:
        self.write_config("{}\n")
        self.git("add", ".kulmine")
        settings.choose(self.root, "verification", "off")
        settings.choose(self.root, "verification", "auto")
        self.assertEqual(self.config.read_text(encoding="utf-8"), "{}\n")

    def test_only_the_file_of_the_main_checkout_holds_the_choices(self) -> None:
        for folder in (self.root.parent, self.root / "src"):
            (folder / ".kulmine").mkdir()
            (folder / ".kulmine" / "config.json").write_text('{"settings": {"verification": "off"}}')
        self.assertEqual(settings.chosen("verification", self.root / "src"), "auto")
        settings.choose(self.root / "src", "verification", "always")
        self.assertEqual(json.loads(self.config.read_text()), {"settings": {"verification": "always"}})

    def test_a_submodule_and_a_worktree_of_a_bare_repository_choose_for_themselves(self) -> None:
        settings.choose(self.root, "verification", "off")
        submodule = self.root / "theme"
        (self.root / ".git" / "modules").mkdir()
        self.git("init", "-q", "--separate-git-dir", str(self.root / ".git" / "modules" / "theme"), str(submodule))
        bare_worktrees = [self.root.parent / folder_name for folder_name in ("blog", "news/main", "forum/main")]
        for bare_repository, worktree in zip(("../blog.git", "../news/.git", "../forum/.git"), bare_worktrees):
            self.git("clone", "-q", "--bare", ".", bare_repository)
            self.git("-C", bare_repository, "worktree", "add", "-q", "--detach", str(worktree))
        self.git("-C", str(bare_worktrees[-1]), "sparse-checkout", "set", "src")  # It moves `bare = true` to another file.
        for checkout in (submodule, *bare_worktrees):
            with self.subTest(checkout=str(checkout.relative_to(self.root.parent))):
                self.assertEqual(settings.chosen("verification", checkout), "auto")
                settings.choose(checkout, "verification", "always")
                self.assertTrue((checkout / ".kulmine" / "config.json").is_file())
        self.assertEqual(settings.chosen("verification", self.root), "off")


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
        registered = "".join((HOOKS / file).read_text(encoding="utf-8") for file in (
            "hooks.json", "modules.tsx", "row/show_row.tsx", "stop/end_turn.py", "git/install_push_check.py"))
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
