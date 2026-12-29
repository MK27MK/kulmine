"""The map of kulmine against the plugin's files: each file is on it, and each moment and setting it names exists. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import architecture  # noqa: E402
import hook_rules  # noqa: E402
import settings  # noqa: E402

PLUGIN = architecture.PLUGIN
# The verbs a hook's name starts with. A new hook may add its own, in the imperative.
IMPERATIVE_VERBS = frozenset("""
block check comment deny end greet hide inject install judge limit load mark name note open pass protect record require search show suggest sync toggle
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
        pieces_in_words = [piece for layer in self.words["layers"] for part in layer["parts"] for piece in part["pieces"]]
        named_files = [file for piece in (*pieces_in_words, *self.words["base"]["pieces"]) for file in (piece["file"], *piece.get("files", []))]
        self.assertEqual([file for file in named_files if not (PLUGIN / file).is_file()], [])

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
        self.assertEqual(self.moments("hooks/schedules/require_skill_invocation.py"), {"PreToolUse": ["scheduled tasks"]})
        self.assertEqual(self.moments("hooks/kb/open_cloud_kb.py")["PostToolUse"], ["add_repo", "Bash"])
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

    def test_each_moment_has_the_words_that_follow_when_beside_a_file(self) -> None:
        self.assertEqual([moment["name"] for moment in self.map["moments"] if not moment.get("when")], [])

    def test_a_guide_goes_off_with_the_part_it_serves(self) -> None:
        settings.choose(self.root, "kb_notes", "off")
        self.assertEqual({piece["file"]: piece["is_off"] for piece in self.part("kb_notes")["pieces"]},
                         {"hooks/kb/search_kb.py": True, "hooks/kb/show_skill_notes.py": True, "rules/kb.md": True, "app/kb.py": False})

    def rules(self) -> dict[str, dict]:
        """Each rule on the map, by its id, as the project has it now."""
        rules = [rule for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"] for rule in part["rules"]]
        self.assertEqual(len({rule["id"] for rule in rules}), len(rules), "name each section of a rules.md in one piece of app/architecture.json")
        return {rule["id"]: rule for rule in rules}

    def test_every_rule_of_the_hooks_is_on_the_map_once(self) -> None:
        ids_in_files = {rule_id for rules_file in hook_rules.rules_files() for rule_id in hook_rules.ids_in(str(rules_file.relative_to(PLUGIN)))}
        self.assertEqual(set(self.rules()), ids_in_files, "name the section in the `rules` of its hook in app/architecture.json")

    def test_a_rule_says_who_checks_it(self) -> None:
        rules = self.rules()
        for rule_id, kind, files in (
                ("CHAT013", "hook", ["hooks/chat/check_final_message.py"]),
                ("TEXT002", "model", ["hooks/stop/end_turn.py", "hooks/judge/judge_text.py"]),
                ("NAME007", "hook", ["hooks/writing/check_written_text.py", "hooks/judge/judge_text.py"]),
                ("KB010", "hook", ["hooks/kb/check_agent_notes.py"]), ("COMMIT002", "guide", [])):
            with self.subTest(rule_id):
                self.assertEqual((rules[rule_id]["kind"], [check["file"] for check in rules[rule_id]["checks"]]), (kind, files))
        self.assertEqual(rules["COMMIT002"]["told_by"], "hooks/git/require_commit.py")
        self.assertEqual((rules["TEXT014"]["path"], rules["TEXT014"]["section"], rules["TEXT014"]["text"]),
                         ("hooks/writing/rules.md", "Writing › Sentences", "Don't use em dashes."))

    def test_a_rule_is_off_once_the_project_turned_off_each_of_its_checks(self) -> None:
        def ids_off() -> set[str]:
            return {rule_id for rule_id, rule in self.rules().items() if rule["is_off"]}
        self.assertEqual(ids_off(), set())
        settings.choose(self.root, "writing_checks", "off")
        # The model still reads the final message against the writing rules, and code still finds its em dashes.
        self.assertIn("NAME001", ids_off())
        self.assertFalse({"TEXT002", "TEXT008", "TEXT014"} & ids_off())
        self.assertEqual([self.rules()[rule_id]["kind"] for rule_id in ("TEXT008", "TEXT014", "NAME007")], ["model", "hook", "hook"])
        settings.choose(self.root, "reply_checks", "off")
        self.assertLessEqual({"TEXT002", "TEXT014", "CHAT005", "CHAT013"}, ids_off())
        self.assertFalse({"KB019", "PUSH001", "COMMIT002"} & ids_off())
        for key in ("push_check", "commits"):
            settings.choose(self.root, key, "off")
        self.assertLessEqual({"PUSH001", "COMMIT001", "COMMIT002"}, ids_off())

    def test_a_part_the_project_turned_off_shows_off(self) -> None:
        settings.choose(self.root, "writing_checks", "off")
        self.assertTrue(self.part("writing_checks")["is_off"])
        self.assertFalse(self.part("verification")["is_off"])
        # The harness files are a part of their own, whose hook the writing checks turn off.
        harness_files = next(part for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"]
                             if part["name"] == "Harness files")
        self.assertFalse(harness_files["is_off"])
        self.assertTrue(harness_files["pieces"][0]["is_off"])


class HarnessFilesOnTheMap(unittest.TestCase):
    """The harness files of the open project, each at the place its mechanism gives it."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def write(self, **text_by_path: str) -> None:
        for path, text in text_by_path.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")

    def own_pieces(self) -> dict[str, dict]:
        """The pieces of the project's layer, by their file."""
        return {piece["file"]: piece for layer in architecture.snapshot(self.root)["layers"] if layer["is_project"]
                for part in layer["parts"] for piece in part["pieces"]}

    def moments(self, path: str) -> list[str]:
        return [acting["moment"] for acting in self.own_pieces()[path]["moments"]]

    def test_a_project_without_harness_files_has_no_layer_of_its_own(self) -> None:
        self.write(**{"README.md": "# Shop\n"})
        self.assertEqual(self.own_pieces(), {})

    def test_each_file_acts_at_the_moment_its_mechanism_loads_it(self) -> None:
        self.write(**{
            "CLAUDE.md": "@AGENTS.md\n", "AGENTS.md": "- Prices are in cents.\n", "till/CLAUDE.md": "- No floats.\n",
            ".claude/rules/tone.md": "- Say you.\n", ".claude/rules/tests.md": '---\npaths:\n  - "tests/**"\n---\n- One assert.\n',
            ".claude/skills/stock/SKILL.md": "---\nname: stock\ndescription: Counts the shelves. Use it at night.\n---\n# Stock\n",
            ".claude/skills/stock/shelves.md": "# Shelves\n",
            ".claude/skills/close/SKILL.md": "---\nname: close\ndisable-model-invocation: true\n---\n# Close\n",
            ".claude/agents/cashier.md": "---\nname: cashier\n---\nCount.\n", ".claude/commands/open.md": "Open the shop.\n",
            "hooks/till/rules.md": "# Till\n", "docs/prices.md": "# Prices\n"})
        at_start, on_message, at_work = ["SessionStart", "SubagentStart"], ["UserPromptSubmit"], ["Tool"]
        for path, moments in {
                "CLAUDE.md": at_start, "AGENTS.md": at_start, "till/CLAUDE.md": at_work, ".claude/rules/tone.md": at_start,
                ".claude/rules/tests.md": at_work, ".claude/skills/stock/SKILL.md": at_work, ".claude/skills/close/SKILL.md": on_message,
                ".claude/agents/cashier.md": at_work, ".claude/commands/open.md": [*on_message, *at_work], "hooks/till/rules.md": []}.items():
            self.assertEqual(self.moments(path), moments, path)
        pieces = self.own_pieces()
        self.assertNotIn("docs/prices.md", pieces)
        self.assertEqual(pieces[".claude/skills/stock/SKILL.md"]["managed"], [".claude/skills/stock/SKILL.md", ".claude/skills/stock/shelves.md"])
        self.assertEqual(pieces[".claude/skills/stock/SKILL.md"]["says"], "Counts the shelves.")
        self.assertIn("`tests/**`", pieces[".claude/rules/tests.md"]["says"])

    def test_agents_md_loads_alone_or_when_claude_md_imports_it(self) -> None:
        self.write(**{"AGENTS.md": "- Prices are in cents.\n"})
        self.assertEqual(self.moments("AGENTS.md"), ["SessionStart", "SubagentStart"])
        self.write(**{"CLAUDE.md": "- Be kind.\n"})
        self.assertEqual(self.moments("AGENTS.md"), [])

    def test_a_key_without_a_value_counts_as_absent(self) -> None:
        for empty_value in ("", " ", " []", " |", "\n  "):
            self.write(**{
                ".claude/rules/tests.md": f"---\npaths:{empty_value}\n---\n- One assert.\n",
                ".claude/skills/stock/SKILL.md": f"---\ndescription:{empty_value}\ndisable-model-invocation:{empty_value}\n---\n# Stock\n"})
            with self.subTest(empty_value=empty_value):
                self.assertEqual(self.moments(".claude/rules/tests.md"), ["SessionStart", "SubagentStart"])
                self.assertEqual(self.moments(".claude/skills/stock/SKILL.md"), ["Tool"])
                self.assertTrue(self.own_pieces()[".claude/skills/stock/SKILL.md"]["says"])

    def test_in_a_checkout_of_kulmine_each_harness_file_is_on_the_map_once(self) -> None:
        shutil.copytree(PLUGIN, self.root, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__", ".claude"))
        paths = architecture.approvals.context_files(self.root, is_harness=True)
        self.assertIn("rules/context.md", paths)
        whole_map = architecture.snapshot(self.root)
        parts = [*(part for layer in whole_map["layers"] for part in layer["parts"]), whole_map["base"]]
        managed = [path for part in parts for piece in part["pieces"] for path in piece["managed"]]
        self.assertEqual(sorted(managed), paths)
        self.assertEqual(sorted(self.own_pieces()), ["AGENTS.md", "CLAUDE.md"])

    def test_the_map_of_another_project_offers_none_of_kulmines_files(self) -> None:
        self.write(**{"rules/context.md": "- Mine.\n"})
        whole_map = architecture.snapshot(self.root)
        self.assertEqual([piece["managed"] for layer in whole_map["layers"] if not layer["is_project"] for part in layer["parts"]
                          for piece in part["pieces"] if piece["managed"]], [])
        self.assertEqual(list(self.own_pieces()), ["rules/context.md"])


if __name__ == "__main__":
    unittest.main()
