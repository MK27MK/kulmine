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
        settings.choose(self.root / "src", "commits", "off")
        self.assertFalse(settings.is_on("commits", self.root / "src"))
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {
            "language": "it", "tracker": {"kind": "linear", "team": "SHOP"}, "settings": {"commits": "off"}})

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
        settings.choose(self.root, "manual_steps", "always")
        settings.choose(self.root, "commit_notes", "off")
        settings.choose(self.root, "manual_steps", "adaptive")
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {"settings": {"commit_notes": "off"}})
        settings.choose(self.root, "commit_notes", "on")
        self.assertEqual(settings.read_config(self.root), {})

    def test_a_choice_no_setting_offers_is_refused(self) -> None:
        for key, option in (("manual_steps", "sometimes"), ("telemetry", "on")):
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
        for choices in ('"off"', '{"manual_steps": "sometimes"}', '{"manual_steps": ["off"]}'):
            self.write_config(f'{{"settings": {choices}}}')
            self.assertEqual(settings.chosen("manual_steps", self.root), "adaptive")

    def test_the_environment_switch_wins_over_the_file(self) -> None:
        settings.choose(self.root, "manual_steps", "always")
        os.environ["KULMINE_STYLE"] = "off"
        self.assertEqual(settings.chosen("manual_steps", self.root), "off")
        snapshot = settings.snapshot(self.root)
        manual_steps = next(setting for layer in snapshot["layers"] for setting in layer["settings"]
                            if setting["key"] == "manual_steps")
        self.assertEqual((manual_steps["choice"], manual_steps["switch"]), ("always", "KULMINE_STYLE"))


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
                    snapshot = settings.snapshot(worktree)
                    self.assertEqual((snapshot["project"], snapshot["file"]), ("shop", str(self.config)))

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


class HooksOff(Project):
    def speaks(self, **environment: str) -> bool:
        """Whether the hook on harness files speaks, at the first edit of a new session."""
        self.n_of_sessions = getattr(self, "n_of_sessions", 0) + 1
        event = {"session_id": f"s{self.n_of_sessions}", "cwd": str(self.root), "tool_input": {"file_path": "AGENTS.md"}}
        completed = subprocess.run(
            [sys.executable, str(HOOKS / "run_hook.py"), "instructions/show_harness_rules.py"], input=json.dumps(event),
            capture_output=True, text=True, check=True, cwd=self.root / "src",
            env={**os.environ, "CLAUDE_PLUGIN_DATA": str(self.root / "plugin"), **environment})
        return bool(completed.stdout)

    def test_a_hook_runs_until_the_project_turns_its_part_off(self) -> None:
        self.assertTrue(self.speaks())
        settings.choose(self.root, "writing_checks", "off")
        self.assertFalse(self.speaks())
        settings.choose(self.root, "writing_checks", "on")
        self.assertTrue(self.speaks())
        self.assertFalse(self.speaks(KULMINE_STYLE="off"))

    def test_every_file_a_switch_turns_off_exists(self) -> None:
        for file in FILES:
            self.assertTrue((HOOKS.parent / file).is_file(), file)

    def test_every_hook_a_switch_turns_off_is_registered(self) -> None:
        registered = "".join((HOOKS / file).read_text(encoding="utf-8") for file in (
            "hooks.json", "modules.tsx", "row/show_row.tsx", "git/install_push_check.py"))
        for file in FILES:
            if file.startswith("hooks/"):
                self.assertIn(file.partition("/")[2].partition(".tsx")[0], registered)

    def test_the_style_switch_turns_every_guide_off(self) -> None:
        guides = {str(guide.relative_to(HOOKS.parent)) for guide in (HOOKS.parent / "rules").rglob("*.md")}
        self.assertEqual({guide for guide in guides if settings.is_file_off(guide, self.root)}, set())
        os.environ["KULMINE_STYLE"] = "off"
        self.assertEqual({guide for guide in guides if not settings.is_file_off(guide, self.root)}, set())


if __name__ == "__main__":
    unittest.main()
