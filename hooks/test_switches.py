#!/usr/bin/env python3
"""The switches of kulmine: which choice wins for a piece, what a press on each switch changes, and that a script that is off never
runs. Run with `python3 -I -m unittest discover -s hooks`."""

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
import run_hook  # noqa: E402
import settings  # noqa: E402
import switches  # noqa: E402

PROTECTIONS = {"hooks/kb/deny_kb_writes.py", "hooks/context/deny_approval_writes.py", "hooks/git/install_push_check.py"}
CONFIG_SKILL, ISSUES = "skills/config/SKILL.md", "skills/config/issues.md"
PIECES = [switch.key for switch in switches.tree().values() if switch.is_piece]
CHANGEABLE_PIECES = [key for key in PIECES if not switches.tree()[key].is_fixed]


class Project(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        (self.root / "src").mkdir(parents=True)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for variable in switches.KEYS_BY_VARIABLE:
            os.environ.pop(variable, None)

    def choose(self, **choice_by_key: str) -> None:
        self.write({"settings": choice_by_key})

    def write(self, config: dict) -> None:
        (self.root / ".kulmine").mkdir(exist_ok=True)
        (self.root / ".kulmine" / "config.json").write_text(json.dumps(config))

    def turn(self, *keys: str, is_on: bool) -> None:
        for key in keys:
            switches.turn(self.root, key, is_on)

    @property
    def off(self) -> set[str]:
        """The pieces that are off."""
        return {key for key in PIECES if not switches.is_on(key, self.root)}

    @property
    def config(self) -> dict:
        return settings.read_config(self.root)


class States(Project):
    def test_everything_is_on_in_a_project_without_choices(self) -> None:
        self.assertEqual(self.off, set())
        self.write({"settings": "off"})
        self.assertEqual(self.off, set())

    def test_a_choice_made_before_each_piece_had_a_switch_keeps_its_meaning(self) -> None:
        for key, files in (
                ("commits", {"rules/git.md"}), ("commit_notes", {"hooks/git/note_commits.py"}),
                ("push_check", {"hooks/git/install_push_check.py"}),
                ("writing_checks", {"rules/writing.md", "rules/naming.md", "hooks/instructions/show_harness_rules.py"}),
                ("kb_notes", {"rules/kb.md", "hooks/kb/search_kb.py", "hooks/kb/show_kb_skills.py", "hooks/kb/open_cloud_kb.py",
                              "hooks/kb/require_page_terms.py"})):
            with self.subTest(key):
                self.choose(**{key: "off"})
                self.assertEqual(self.off, files)
                self.choose(**{key: "on"})
                self.assertEqual(self.off, set())

    def test_a_choice_of_an_earlier_version_kulmine_dropped_turns_nothing_off(self) -> None:
        self.choose(verification="off", context_marks="off", writing_rules="off", solutions="mvp", result_comments="off")
        self.assertEqual(self.off, set())

    def test_the_closest_choice_wins(self) -> None:
        self.write({"settings": {"all": "off", "layer:interaction": "on", "part:chat": "off", "rules/replies.md": "on"}})
        self.assertTrue(switches.is_on("rules/replies.md", self.root))
        self.assertFalse(switches.is_on("skills/critique/SKILL.md", self.root))
        self.assertTrue(switches.is_on("skills/pages/SKILL.md", self.root))
        self.assertFalse(switches.is_on("agents/verifier.md", self.root))

    def test_a_file_inside_a_skill_is_off_with_the_skill(self) -> None:
        self.turn(CONFIG_SKILL, is_on=False)
        self.assertEqual(self.off, {CONFIG_SKILL, ISSUES, "skills/config/project-files.md", "skills/config/cloud-sessions.md"})
        self.assertEqual(switches.of_project(self.root).cause_of(ISSUES), CONFIG_SKILL)

    def test_a_switch_names_the_pieces_outside_it_that_go_off_with_it(self) -> None:
        everything_on = switches.Switches({})
        self.assertEqual(everything_on.followers_outside("skills/self-improvement/SKILL.md"),
                         ["skills/self-improvement/instructing-agents/harness.md", "skills/self-improvement/instructing-agents/context.md"])
        self.assertEqual(everything_on.followers_outside("kb_notes"), ["hooks/kb/open_cloud_kb.py", "hooks/kb/require_page_terms.py"])
        self.assertEqual(everything_on.followers_outside(switches.ALL), [])

    def test_the_cause_is_the_switch_that_decided(self) -> None:
        self.choose(kb_notes="off", **{"part:chat": "off", "rules/judgment.md": "off"})
        project_switches = switches.of_project(self.root)
        for key, cause in (("rules/kb.md", "kb_notes"), ("hooks/kb/open_cloud_kb.py", "kb_notes"), ("rules/replies.md", "part:chat"),
                           ("rules/judgment.md", "rules/judgment.md"), ("rules/git.md", "")):
            self.assertEqual(project_switches.cause_of(key), cause, key)

    def test_the_environment_turns_the_style_off_in_every_project(self) -> None:
        self.choose(commits="on", **{"rules/replies.md": "on"})
        os.environ["KULMINE_STYLE"] = "off"
        guides = {f"rules/{guide.name}" for guide in (HOOKS.parent / "rules").glob("*.md")} - {"rules/harness-files.md"}
        self.assertLessEqual(guides, self.off)
        self.assertIn("hooks/instructions/show_harness_rules.py", self.off)
        self.assertNotIn("skills/pages/SKILL.md", self.off)
        self.assertEqual(switches.of_project(self.root).variable_of("rules/git.md"), "KULMINE_STYLE")
        os.environ["KULMINE_STYLE"] = "on"
        self.assertEqual(self.off, set())

    def test_every_key_the_code_names_is_in_the_tree(self) -> None:
        named_keys = {key for keys in switches.KEYS_BY_VARIABLE.values() for key in keys}
        self.assertLessEqual(named_keys, set(switches.tree()))


class Changes(Project):
    def test_each_piece_goes_off_alone_and_comes_back(self) -> None:
        for key in CHANGEABLE_PIECES:
            with self.subTest(key):
                self.turn(key, is_on=False)
                dependents = {other for other in PIECES if switches.tree()[other].needs == key}
                self.assertEqual(self.off, {key} | dependents)
                self.turn(key, is_on=True)
                self.assertEqual((self.off, self.config), (set(), {}))

    def test_a_group_goes_off_whole_but_for_the_protections(self) -> None:
        for key in [key for key, switch in switches.tree().items() if not switch.is_piece and not switch.is_protection]:
            with self.subTest(key):
                self.turn(key, is_on=False)
                pieces = {piece.key for piece in switches.of_project(self.root).pieces(key)}
                self.assertLessEqual(pieces - PROTECTIONS, self.off)
                self.assertEqual(self.off & PROTECTIONS, set())
                self.assertEqual(len(self.config["settings"]), 1)
                self.turn(key, is_on=True)
                self.assertEqual((self.off, self.config), (set(), {}))

    def test_a_protection_has_its_own_switch(self) -> None:
        self.turn("push_check", *PROTECTIONS - {"hooks/git/install_push_check.py"}, is_on=False)
        self.assertEqual(self.off, PROTECTIONS)

    def test_a_group_comes_back_as_it_was(self) -> None:
        self.turn("rules/replies.md", "part:pages", is_on=False)
        before = (self.off, self.config)
        for key in ("layer:interaction", "all"):
            self.turn(key, is_on=False)
            self.turn(key, is_on=True)
            self.assertEqual((self.off, self.config), before)

    def test_enable_all_turns_on_the_pieces_the_project_disabled_by_name(self) -> None:
        self.turn("rules/replies.md", "part:pages", "kb_notes", "push_check", CONFIG_SKILL, is_on=False)
        self.turn("all", is_on=True)
        self.assertEqual((self.off, self.config), (set(), {}))

    def test_one_piece_comes_on_in_a_group_that_is_off_and_leaves_the_others_off(self) -> None:
        self.turn("all", is_on=False)
        everything = self.off
        self.turn("rules/replies.md", is_on=True)
        self.assertEqual(self.off, everything - {"rules/replies.md"})
        self.turn("rules/replies.md", is_on=False)
        self.assertEqual((self.off, self.config), (everything, {"settings": {"all": "off"}}))
        self.turn("rules/replies.md", "part:pages", is_on=True)
        self.turn("all", is_on=False)
        self.assertEqual((self.off, self.config), (everything, {"settings": {"all": "off"}}))

    def test_a_file_inside_a_skill_brings_the_skill_back_with_it(self) -> None:
        self.turn("all", is_on=False)
        self.turn(ISSUES, is_on=True)
        self.assertTrue(switches.is_on(CONFIG_SKILL, self.root))
        self.assertFalse(switches.is_on("skills/config/project-files.md", self.root))
        self.turn("all", is_on=True)
        self.turn(CONFIG_SKILL, is_on=False)
        self.turn(ISSUES, is_on=True)
        self.assertEqual(self.off, set())

    def test_a_group_that_comes_back_leaves_a_skill_disabled_before_it_off(self) -> None:
        for key in (CONFIG_SKILL, "part:web-app", "layer:interaction"):
            for group in ("layer:git", "all"):
                with self.subTest(key, group=group):
                    self.turn(key, is_on=False)
                    before = self.off
                    self.turn(group, is_on=False)
                    self.turn(group, is_on=True)
                    self.assertEqual(self.off, before)
                    self.turn("all", is_on=True)
        self.turn("all", is_on=False)
        self.turn("layer:git", is_on=True)
        self.assertNotIn(ISSUES, self.off)

    def test_the_choices_of_kulmine_keep_the_rest_of_the_file(self) -> None:
        self.write({"language": "it", "settings": {"manual_steps": "always", "solutions": "mvp"}})
        self.turn("part:manual-steps", is_on=False)
        self.assertEqual(self.config["settings"], {"manual_steps": "always", "solutions": "mvp", "part:manual-steps": "off"})
        self.turn("part:manual-steps", is_on=True)
        self.assertEqual(self.config, {"language": "it", "settings": {"manual_steps": "always", "solutions": "mvp"}})

    def test_an_undo_puts_back_the_choices_and_a_redo_makes_them_again(self) -> None:
        self.turn("all", is_on=False)
        self.turn("rules/replies.md", "part:pages", is_on=True)
        before = self.config
        earlier = switches.turn(self.root, "all", is_on=False)
        later = switches.put_back(self.root, earlier)
        self.assertEqual(self.config, before)
        switches.put_back(self.root, later)
        self.assertEqual(self.config, {"settings": {"all": "off"}})

    def test_a_key_without_a_switch_is_refused(self) -> None:
        for key in ("telemetry", "hooks/guides/inject_guides.py", "hooks/disabled/block_disabled_pieces.py"):
            with self.assertRaises(settings.Invalid):
                switches.turn(self.root, key, is_on=False)
        for choice_by_key in ({"telemetry": None}, {"all": "sometimes"}, {"manual_steps": "off"}, {"all": ["off"]}):
            with self.assertRaises(settings.Invalid):
                switches.put_back(self.root, choice_by_key)
        self.assertEqual(self.config, {})


class ScriptsOff(Project):
    def runs(self, script: str) -> bool:
        """Whether `run_hook.py` starts the script in the project."""
        with mock.patch.object(sys, "argv", ["run_hook.py", script]), mock.patch.object(sys, "path", [*sys.path]), \
                mock.patch("os.getcwd", return_value=str(self.root / "src")), mock.patch("runpy.run_path") as start:
            run_hook.main()
        return start.called

    def test_no_script_runs_while_its_piece_is_off(self) -> None:
        scripts = [key for key in CHANGEABLE_PIECES if key.startswith("hooks/") and key.endswith(".py")]
        self.assertGreater(len(scripts), 15)
        for key in scripts:
            with self.subTest(key):
                self.assertTrue(self.runs(key.removeprefix("hooks/")))
                self.turn(key, is_on=False)
                self.assertFalse(self.runs(key.removeprefix("hooks/")))
                self.turn(key, is_on=True)

    def test_an_open_session_follows_a_switch_from_the_next_run_of_the_script(self) -> None:
        def speaks(session: str) -> bool:
            event = {"session_id": session, "cwd": str(self.root), "tool_input": {"file_path": "AGENTS.md"}}
            return bool(subprocess.run(
                [sys.executable, str(HOOKS / "run_hook.py"), "instructions/show_harness_rules.py"], input=json.dumps(event),
                capture_output=True, text=True, check=True, cwd=self.root / "src",
                env={**os.environ, "CLAUDE_PLUGIN_DATA": str(self.root / "plugin")}).stdout)
        self.turn("writing_checks", is_on=False)
        self.assertFalse(speaks("s1"))
        self.turn("writing_checks", is_on=True)
        self.assertTrue(speaks("s1"))

    def test_each_piece_is_of_a_kind_a_switch_stops(self) -> None:
        """Each kind has a mechanism of its own (`switches.py`): a new kind of file needs one, and a test that shows it."""
        for key in PIECES:
            self.assertRegex(key, r"^(hooks/.+\.(py|tsx)|rules/.+\.md|skills/.+\.md|agents/.+\.md)$")
            self.assertTrue((HOOKS.parent / key).is_file(), key)


if __name__ == "__main__":
    unittest.main()
