"""The map of kulmine against the plugin's files: each file is on it, and each moment and setting it names exists. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import architecture  # noqa: E402
import settings  # noqa: E402

PLUGIN = architecture.PLUGIN
# The verbs a hook's name starts with. A new hook may add its own, in the imperative.
IMPERATIVE_VERBS = frozenset("""
block check deny end hand hide inject install judge limit mark name note open pass protect require search show suggest sync toggle
""".split())
FOLDERS = ("agents", "app", "bin", "hooks", "rules", "skills")


def plugin_files() -> set[str]:
    """Each file of the plugin except its tests."""
    return {str(file.relative_to(PLUGIN)) for folder in FOLDERS for file in (PLUGIN / folder).rglob("*")
            if file.is_file() and "__pycache__" not in file.parts and not file.name.startswith((".", "test_"))
            and ".test." not in file.name}


class Architecture(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.words = json.loads(architecture.WORDS.read_text(encoding="utf-8"))
        self.map = architecture.snapshot(self.root)
        self.parts = [part for layer in self.map["layers"] for part in layer["parts"]]
        self.pieces = [piece for part in (*self.parts, self.map["base"]) for piece in part["pieces"]]

    def part(self, key: str) -> dict:
        """The part of the setting `key`, as the project has it now."""
        words = [part.get("setting") for layer in self.words["layers"] for part in layer["parts"]]
        parts = [part for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"]]
        return parts[words.index(key)]

    def moments(self, file: str) -> dict[str, list[str]]:
        """The moments the piece `file` acts in, with the tools it waits for in each."""
        piece = next(piece for piece in self.pieces if piece["file"] == file)
        return {moment["moment"]: moment["tools"] for moment in piece["moments"]}

    def test_every_file_of_the_plugin_is_on_the_map(self) -> None:
        mapped_files = {file for piece in self.pieces for file in piece["files"]}
        self.assertEqual(plugin_files() - mapped_files, set(), "name these files in a piece of app/architecture.json")
        self.assertEqual([file for file in mapped_files if not (PLUGIN / file).is_file()], [])

    def test_a_file_is_one_piece_only(self) -> None:
        files = [piece["file"] for piece in self.pieces]
        self.assertEqual(sorted(files), sorted(set(files)))

    def test_a_hook_that_acts_in_several_moments_says_what_it_does_in_each(self) -> None:
        moment_ids = [moment["id"] for moment in self.map["moments"]]
        pieces_in_words = [piece for layer in self.words["layers"] for part in layer["parts"] for piece in part["pieces"]]
        for words in (*pieces_in_words, *self.words["base"]["pieces"]):
            acts_in = self.moments(words["file"])
            with self.subTest(words["file"]):
                self.assertLessEqual(set(acts_in), set(moment_ids))
                if "at" in words or (len(acts_in) > 1 and words["file"].startswith("hooks/")):
                    self.assertEqual(set(words.get("at", {})), set(acts_in))

    def test_the_name_of_a_hook_is_an_imperative(self) -> None:
        """Both the name of its file and the name on the map."""
        hooks = [piece for piece in self.pieces if piece["kind"] in ("hook", "module")]
        self.assertTrue(hooks)
        for hook in hooks:
            for name in (Path(hook["file"]).stem.replace("_", " "), hook["name"]):
                with self.subTest(hook["file"], name=name):
                    self.assertIn(name.split()[0].lower(), IMPERATIVE_VERBS,
                                  "start the hook's name with the verb of its action, in the imperative")

    def test_every_registered_hook_is_a_hook_on_the_map(self) -> None:
        hooks_on_the_map = {piece["file"] for piece in self.pieces if piece["kind"] == "hook"}
        self.assertEqual(set(architecture.hook_moments()) - hooks_on_the_map, set(),
                         "give each of these hooks a piece of its own in app/architecture.json")

    def test_the_moments_of_a_hook_come_from_the_registered_hooks(self) -> None:
        self.assertEqual(self.moments("hooks/judge/judge_text.py"),
                         {"PreToolUse": ["Bash", "Linear"], "PostToolUse": ["Edit", "Write"]})
        self.assertEqual(list(self.moments("hooks/verify/require_verification.py")),
                         ["SessionStart", "UserPromptSubmit", "SubagentStart", "SubagentStop", "Stop"])
        self.assertEqual(self.moments("hooks/verify/require_verification.py")["SubagentStop"], ["kulmine:verifier"])
        self.assertEqual(self.moments("hooks/git/note_commits.py"), {"PostToolUse": ["Bash"]})
        self.assertEqual(self.moments("hooks/kb/open_cloud_kb.py")["PostToolUse"], ["add_repo"])
        self.assertEqual(self.moments("hooks/chat/check_final_message.py"), {"Stop": []})
        self.assertEqual(self.moments("skills/critique/SKILL.md"), {"UserPromptSubmit": []})
        self.assertEqual(self.moments("skills/pages/SKILL.md"), {"Tool": []})

    def test_the_layers_and_the_settings_are_those_of_the_settings_screen(self) -> None:
        self.assertEqual([layer["name"] for layer in self.map["layers"]], list(settings.LAYERS))
        for layer in self.words["layers"]:
            keys = [part["setting"] for part in layer["parts"] if "setting" in part]
            self.assertEqual(sorted(keys), sorted(setting.key for setting in settings.SETTINGS if setting.layer == layer["name"]))

    def test_a_part_with_a_setting_says_what_the_settings_screen_says(self) -> None:
        for key, setting in settings.SETTING_BY_KEY.items():
            with self.subTest(key):
                part = self.part(key)
                self.assertEqual((part["name"], part["summary"]), (setting.label, setting.description))
        for words in (part for layer in self.words["layers"] for part in layer["parts"]):
            self.assertEqual({"setting", "name", "summary"} & set(words),
                             {"setting"} if "setting" in words else {"name", "summary"})

    def test_each_file_of_a_setting_is_in_its_part_or_shows_off_with_it(self) -> None:
        for setting in settings.SETTINGS:
            for option in (settings.OFF, setting.default):
                # An environment switch turns off most settings, and the project's choice the others.
                if not setting.switch:
                    settings.choose(self.root, setting.key, option)
                with mock.patch.dict(os.environ, {setting.switch: option} if setting.switch else {}):
                    pieces = [piece for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"]
                              for piece in part["pieces"] if set(piece["files"]) & set(setting.files)]
                    self.assertTrue(pieces, setting.key)
                    self.assertEqual({piece["is_off"] for piece in pieces}, {option == settings.OFF}, setting.key)

    def test_the_story_uses_pieces_in_the_moments_they_act_in(self) -> None:
        for step in self.map["story"]["steps"]:
            with self.subTest(step["says"]):
                self.assertIn(step["moment"], self.moments(step["file"]))
        moment_ids = {moment["id"] for moment in self.map["moments"]}
        self.assertLessEqual({end for way_back in self.map["returns"] for end in (way_back["from"], way_back["to"])},
                             moment_ids)

    def test_a_guide_goes_off_with_the_part_it_serves(self) -> None:
        settings.choose(self.root, "kb_notes", "off")
        self.assertEqual({piece["file"]: piece["is_off"] for piece in self.part("kb_notes")["pieces"]},
                         {"hooks/kb/search_kb.py": True, "rules/kb.md": True,
                          "hooks/kb/suggest_kb.py": True, "app/kb.py": False})

    def test_a_part_the_project_turned_off_shows_off(self) -> None:
        settings.choose(self.root, "writing_checks", "off")
        self.assertTrue(self.part("writing_checks")["is_off"])
        self.assertFalse(self.part("verification")["is_off"])
        # The harness files are a part of their own, whose hook the writing checks turn off.
        harness_files = next(part for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"]
                             if part["name"] == "Harness files")
        self.assertFalse(harness_files["is_off"])
        self.assertTrue(harness_files["pieces"][0]["is_off"])

    def test_the_guide_on_solutions_is_the_one_in_force(self) -> None:
        for option in ("mvp", "long-term"):
            settings.choose(self.root, "solutions", option)
            part = self.part("solutions")
            self.assertEqual(part["choice"], settings.SETTING_BY_KEY["solutions"].options[option])
            self.assertEqual(part["pieces"][0]["file"], f"rules/solutions/{option}.md")
        with mock.patch.dict(os.environ, KULMINE_STYLE="off"):
            self.assertEqual((self.part("solutions")["choice"], self.part("solutions")["is_off"]), ("Off", True))


if __name__ == "__main__":
    unittest.main()
