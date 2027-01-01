#!/usr/bin/env python3
"""The project's configuration file and the options that tune kulmine: the choices, their defaults and the file that holds them. Run
with `python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
import settings  # noqa: E402


class Project(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        (self.root / "src").mkdir(parents=True)
        self.config = self.root / ".kulmine" / "config.json"

    def write_config(self, text: str) -> None:
        self.config.parent.mkdir(exist_ok=True)
        self.config.write_text(text, encoding="utf-8")


class Choices(Project):
    def test_a_project_without_choices_takes_every_default(self) -> None:
        for setting in settings.SETTINGS:
            self.assertEqual(settings.chosen(setting.key, self.root), setting.default)
            self.assertIn(setting.default, setting.options)

    def test_the_guide_of_a_setting_has_a_section_for_each_option(self) -> None:
        for setting in settings.SETTINGS:
            headings = (HOOKS.parent / setting.guide).read_text(encoding="utf-8").splitlines()
            for option in setting.options.values():
                self.assertIn(f"## {option.label}", headings)

    def test_the_command_changes_a_choice_and_refuses_an_unknown_one(self) -> None:
        def run(*arguments: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(HOOKS.parent / "bin" / "kulmine"), "settings", *arguments], cwd=self.root,
                                  capture_output=True, text=True)

        self.assertIn("work_place branch worktree *main", run("work_place", "main").stdout)
        self.assertEqual(settings.chosen("work_place", self.root), "main")
        refused = run("work_place", "moon")
        self.assertEqual((refused.returncode, settings.chosen("work_place", self.root)), (1, "main"))
        self.assertIn("moon", refused.stderr)

    def test_a_choice_reaches_the_subfolders_and_keeps_the_rest_of_the_file(self) -> None:
        self.write_config('{"language": "it", "tracker": {"kind": "linear", "team": "SHOP"}}')
        settings.choose(self.root / "src", "manual_steps", "never")
        self.assertEqual(settings.chosen("manual_steps", self.root / "src"), "never")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {
            "language": "it", "tracker": {"kind": "linear", "team": "SHOP"}, "settings": {"manual_steps": "never"}})

    def test_a_choice_taken_back_leaves_the_file_as_it_was(self) -> None:
        for text in ('{\n    "language": {"tracker": "it"},\n\n    "settings": {"commits": "off"}\n}', '{"language":{"tracker":"it"}}\n',
                     '{\n\t"language": {\n\t\t"tracker": "it"\n\t}\n}\n'):
            self.write_config(text)
            settings.choose(self.root, "manual_steps", "never")
            self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")).pop("settings")["manual_steps"], "never")
            settings.choose(self.root, "manual_steps", "adaptive")
            self.assertEqual(self.config.read_text(encoding="utf-8"), text)

    def test_a_choice_taken_back_leaves_no_file_where_there_was_none(self) -> None:
        settings.choose(self.root, "manual_steps", "never")
        settings.choose(self.root, "manual_steps", "adaptive")
        self.assertFalse(self.config.exists())

    def test_the_default_leaves_the_file(self) -> None:
        self.write_config('{"settings": {"commit_notes": "off", "manual_steps": "always"}}')
        settings.choose(self.root, "manual_steps", "adaptive")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {"settings": {"commit_notes": "off"}})

    def test_a_change_returns_the_earlier_choices_for_its_undo(self) -> None:
        self.assertEqual(settings.choose(self.root, "manual_steps", "always"), {"manual_steps": None})
        self.assertEqual(settings.choose(self.root, "manual_steps", "never"), {"manual_steps": "always"})

    def test_a_choice_no_setting_offers_is_refused(self) -> None:
        for key, option in (("manual_steps", "sometimes"), ("manual_steps", "off"), ("commits", "off")):
            with self.assertRaises(settings.Invalid):
                settings.choose(self.root, key, option)
        self.assertFalse(self.config.exists())

    def test_an_unreadable_file_gives_the_defaults_and_is_never_overwritten(self) -> None:
        for broken in ("{", "[]"):
            self.write_config(broken)
            self.assertEqual(settings.chosen("manual_steps", self.root), "adaptive")
            with self.assertRaises(settings.Invalid):
                settings.choose(self.root, "manual_steps", "never")
            self.assertEqual(self.config.read_text(encoding="utf-8"), broken)

    def test_an_unknown_option_in_the_file_gives_the_default(self) -> None:
        for choices in ('"off"', '{"manual_steps": "sometimes"}', '{"manual_steps": "off"}', '{"manual_steps": ["off"]}'):
            self.write_config(f'{{"settings": {choices}}}')
            self.assertEqual(settings.chosen("manual_steps", self.root), "adaptive")


class ChoicesOfARepository(Project):
    def setUp(self) -> None:
        super().setUp()
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "Start")

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *arguments], cwd=self.root, check=True)

    def test_a_worktree_follows_the_main_checkout_whatever_file_its_branch_holds(self) -> None:
        self.write_config('{"settings": {"manual_steps": "never"}}')
        for branch, commands in (("ignores-the-file", ()),
                                 ("commits-the-file", (("add", ".kulmine"), ("commit", "-qm", "Add the file")))):
            for command in commands:
                self.git(*command)
            for worktree in (self.root / ".claude" / "worktrees" / branch, self.root.parent / f"shop-{branch}"):
                with self.subTest(worktree=str(worktree.relative_to(self.root.parent))):
                    self.git("worktree", "add", "-q", "--detach", str(worktree))
                    settings.choose(self.root, "manual_steps", "always")
                    self.assertEqual(settings.chosen("manual_steps", worktree), "always")
                    settings.choose(worktree, "manual_steps", "never")
                    self.assertEqual(settings.chosen("manual_steps", self.root / "src"), "never")
                    self.assertEqual(settings.project_name(worktree), "shop")

    def test_an_empty_file_git_tracks_stays(self) -> None:
        self.write_config("{}\n")
        self.git("add", ".kulmine")
        settings.choose(self.root, "manual_steps", "never")
        settings.choose(self.root, "manual_steps", "adaptive")
        self.assertEqual(self.config.read_text(encoding="utf-8"), "{}\n")

    def test_only_the_file_of_the_main_checkout_holds_the_choices(self) -> None:
        for folder in (self.root.parent, self.root / "src"):
            (folder / ".kulmine").mkdir()
            (folder / ".kulmine" / "config.json").write_text('{"settings": {"manual_steps": "never"}}')
        self.assertEqual(settings.chosen("manual_steps", self.root / "src"), "adaptive")
        settings.choose(self.root / "src", "manual_steps", "always")
        self.assertEqual(json.loads(self.config.read_text()), {"settings": {"manual_steps": "always"}})

    def test_a_submodule_and_a_worktree_of_a_bare_repository_choose_for_themselves(self) -> None:
        settings.choose(self.root, "manual_steps", "never")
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
                self.assertEqual(settings.chosen("manual_steps", checkout), "adaptive")
                settings.choose(checkout, "manual_steps", "always")
                self.assertTrue((checkout / ".kulmine" / "config.json").is_file())
        self.assertEqual(settings.chosen("manual_steps", self.root), "never")


if __name__ == "__main__":
    unittest.main()
