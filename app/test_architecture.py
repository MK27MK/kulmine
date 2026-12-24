"""The map of kulmine against the plugin's files: each file is on it, and each moment and setting it names exists. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import architecture  # noqa: E402
import settings  # noqa: E402

PLUGIN = architecture.PLUGIN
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

    def test_the_moments_of_a_hook_come_from_the_registered_hooks(self) -> None:
        self.assertEqual(self.moments("hooks/judge/judge_text.py"),
                         {"PreToolUse": ["Bash", "Linear"], "PostToolUse": ["Edit", "Write"]})
        self.assertEqual(list(self.moments("hooks/verify/require_verification.py")),
                         ["SessionStart", "UserPromptSubmit", "SubagentStart", "SubagentStop", "Stop"])
        self.assertEqual(self.moments("hooks/chat/check_final_message.py"), {"Stop": []})
        self.assertEqual(self.moments("skills/critique/SKILL.md"), {"UserPromptSubmit": []})
        self.assertEqual(self.moments("skills/pages/SKILL.md"), {"Tool": []})

    def test_the_layers_and_the_settings_are_those_of_the_settings_screen(self) -> None:
        self.assertEqual([layer["name"] for layer in self.map["layers"]], list(settings.LAYERS))
        self.assertEqual(sorted(part["setting"]["key"] for part in self.parts if part["setting"]),
                         sorted(settings.SETTING_BY_KEY))
        for layer in self.map["layers"]:
            for part in layer["parts"]:
                if part["setting"]:
                    self.assertEqual(settings.SETTING_BY_KEY[part["setting"]["key"]].layer, layer["name"])

    def test_the_story_uses_pieces_in_the_moments_they_act_in(self) -> None:
        for step in self.map["story"]["steps"]:
            with self.subTest(step["says"]):
                self.assertIn(step["moment"], self.moments(step["file"]))
        moment_ids = {moment["id"] for moment in self.map["moments"]}
        self.assertLessEqual({end for way_back in self.map["returns"] for end in (way_back["from"], way_back["to"])},
                             moment_ids)

    def test_a_guide_goes_off_with_the_part_it_serves(self) -> None:
        settings.choose(self.root, "kb_notes", "off")
        notes = next(part for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"]
                     if part["id"] == "notes")
        self.assertEqual({piece["file"]: piece["is_off"] for piece in notes["pieces"]},
                         {"hooks/vault/find_vault_notes.py": True, "rules/vault.md": True,
                          "hooks/vault/suggest_vault_connect.py": True, "app/vault.py": False})

    def test_a_part_the_project_turned_off_shows_off(self) -> None:
        settings.choose(self.root, "writing_checks", "off")
        settings.choose(self.root, "solutions", "mvp")
        map_after = architecture.snapshot(self.root)
        part_by_id = {part["id"]: part for layer in map_after["layers"] for part in layer["parts"]}
        self.assertTrue(part_by_id["writing-checks"]["is_off"])
        self.assertFalse(part_by_id["verifier"]["is_off"])
        self.assertEqual(part_by_id["way-of-working"]["setting"]["choice"], "MVP")
        # The harness files are a part of their own, whose hook the writing checks turn off.
        self.assertFalse(part_by_id["harness-files"]["is_off"])
        self.assertTrue(part_by_id["harness-files"]["pieces"][0]["is_off"])


if __name__ == "__main__":
    unittest.main()
