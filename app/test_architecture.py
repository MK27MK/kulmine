"""The map of kulmine against the plugin's files: each file that acts on the agent is on it, and each moment and setting it names exists. Run with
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
import switches  # noqa: E402

PLUGIN = architecture.PLUGIN
# The verbs a hook's name starts with. A new hook may add its own, in the imperative.
IMPERATIVE_VERBS = frozenset("""
block check comment deny end greet hide inject install judge limit load mark name note open pass protect record require search show suggest sync toggle
""".split())
FOLDERS = ("agents", "hooks", "rules", "skills")


def acting_files() -> set[str]:
    """Each guide, skill, subagent and mod of the plugin, without the tests. The hooks come from `hook_moments`."""
    return {str(file.relative_to(PLUGIN)) for folder in FOLDERS for file in (PLUGIN / folder).rglob("*")
            if file.suffix in (".md", ".tsx") and ".test." not in file.name}


class Architecture(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.words = json.loads(architecture.WORDS.read_text(encoding="utf-8"))
        self.map = architecture.snapshot(self.root)
        self.parts = [part for layer in self.map["layers"] for part in layer["parts"]]
        self.pieces = [piece for part in self.parts for piece in part["pieces"]]

    def part(self, key: str) -> dict:
        """The part with the switch `key`, as the project has it now."""
        return next(part for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"] if part["switch"]["key"] == key)

    def piece(self, file: str) -> dict:
        """The piece `file`, as the project has it now."""
        return next(piece for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"] for piece in part["pieces"]
                    if piece["file"] == file)

    def moments(self, file: str) -> dict[str, list[str]]:
        """The moments the piece `file` acts in, with the tools it waits for in each."""
        piece = next(piece for piece in self.pieces if piece["file"] == file)
        return {moment["moment"]: moment["tools"] for moment in piece["moments"]}

    def test_every_file_that_acts_on_the_agent_is_on_the_map(self) -> None:
        mapped_files = {file for piece in self.pieces for file in piece["files"]}
        self.assertEqual(acting_files() - mapped_files, set(), "name these files in a piece of app/architecture.json")
        pieces_in_words = [piece for layer in self.words["layers"] for part in layer["parts"] for piece in part["pieces"]]
        named_files = [file for piece in pieces_in_words for file in (piece["file"], *piece.get("files", []))]
        self.assertEqual([file for file in named_files if not (PLUGIN / file).is_file()], [])

    def test_a_file_is_one_piece_only(self) -> None:
        files = [piece["file"] for piece in self.pieces]
        self.assertEqual(sorted(files), sorted(set(files)))

    def test_a_hook_that_acts_in_several_moments_says_what_it_does_in_each(self) -> None:
        moment_ids = [moment["id"] for moment in self.map["moments"]]
        pieces_in_words = [piece for layer in self.words["layers"] for part in layer["parts"] for piece in part["pieces"]]
        for words in pieces_in_words:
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
        self.assertEqual(self.moments("hooks/instructions/show_harness_rules.py"), {"PreToolUse": ["Edit", "Write", "NotebookEdit"]})
        self.assertEqual(self.moments("hooks/git/note_commits.py"), {"PostToolUse": ["Bash"]})
        self.assertEqual(self.moments("hooks/schedules/require_skill_invocation.py"), {"PreToolUse": ["scheduled tasks"]})
        self.assertEqual(self.moments("hooks/kb/open_cloud_kb.py")["PostToolUse"], ["add_repo", "Bash"])
        self.assertEqual(self.moments("skills/critique/SKILL.md"), {"UserPromptSubmit": []})
        self.assertEqual(self.moments("skills/pages/SKILL.md"), {"Tool": []})

    def test_every_node_of_the_map_has_a_key_of_its_own_that_no_earlier_setting_had(self) -> None:
        """A key an earlier version of kulmine wrote in a project's file would give the old choice a new meaning."""
        layers = self.words["layers"]
        keys = [node["key"] for node in (*layers, *(part for layer in layers for part in layer["parts"]))]
        self.assertEqual(len(set(keys)), len(keys))
        first_switches = {"kb_notes", "writing_checks", "commits", "commit_notes", "push_check"}
        self.assertLessEqual(first_switches, set(keys))
        for key in set(keys) - first_switches:
            self.assertRegex(key, r"^(layer|part):[a-z-]+$")

    def test_each_option_of_a_part_says_what_it_does(self) -> None:
        self.assertEqual({part["setting"] for layer in self.words["layers"] for part in layer["parts"] if "setting" in part},
                         set(settings.SETTING_BY_KEY))
        settings.choose(self.root, "manual_steps", "always")
        setting = self.part("part:manual-steps")["setting"]
        self.assertEqual((setting["key"], setting["option"]), ("manual_steps", "always"))
        self.assertEqual([option["option"] for option in setting["options"]], ["never", "adaptive", "always"])
        self.assertTrue(all(option["label"] and option["description"] for option in setting["options"]))
        commits_setting = self.part("commits")["setting"]
        self.assertEqual([option["option"] for option in commits_setting["options"]], ["branch", "worktree", "main"])

    def test_every_piece_has_a_switch_or_the_reason_why_it_has_none(self) -> None:
        for piece in self.pieces:
            with self.subTest(piece["file"]):
                self.assertNotEqual(bool(piece["switch"]), bool(piece["always_on"]))
                # The words for a kind say the loss of a guide or a skill, next to the words on its job, and of no other file.
                self.assertTrue(piece["always_on"] or piece["off_says"])
                self.assertFalse(piece["kind"] == "guide" and not piece["file"].startswith("rules/") and piece["off_says"] == self.words["off"]["guide"])
        self.assertEqual({piece["file"] for piece in self.pieces if piece["always_on"]},
                         {"hooks/guides/inject_guides.py", "hooks/disabled/block_disabled_pieces.py"})

    def test_the_only_piece_of_a_part_shares_its_switch(self) -> None:
        for part in self.parts:
            for piece in filter(lambda piece: piece["switch"], part["pieces"]):
                self.assertEqual(piece["switch"]["key"], part["switch"]["key"] if len(part["pieces"]) == 1 else piece["file"])

    def test_the_time_a_change_counts_from_follows_the_way_each_kind_reaches_a_session(self) -> None:
        for file, effect in (
                ("hooks/kb/deny_kb_writes.py", "call"), ("hooks/git/note_commits.py", "call"), ("hooks/kb/search_kb.py", "message"),
                ("hooks/kb/show_kb_skills.py", "start"), ("hooks/kb/open_cloud_kb.py", "start"), ("hooks/git/install_push_check.py", "push"),
                ("rules/judgment.md", "message"), ("skills/pages/SKILL.md", "use"), ("skills/config/issues.md", "use"),
                ("agents/verifier.md", "use"), ("hooks/row/show_row.tsx", "interface")):
            self.assertEqual(self.piece(file)["effect"], effect, file)
        effect_ids = [effect["id"] for effect in self.map["effects"]]
        self.assertLessEqual({piece["effect"] for piece in self.pieces}, set(effect_ids))
        self.assertEqual(effect_ids[-1], "start", "the latest comes last: the toast of a group names it")

    def test_the_map_shows_the_state_of_each_switch_and_its_cause(self) -> None:
        switches.turn(self.root, "part:chat", is_on=False)
        replies = self.piece("rules/replies.md")
        self.assertEqual((replies["is_off"], replies["switch"]["is_on"], replies["switch"]["off_with"]), (True, False, "part:chat"))
        self.assertFalse(self.part("part:chat")["switch"]["is_on"])
        self.assertTrue(self.piece("skills/pages/SKILL.md")["switch"]["is_on"])
        with mock.patch.dict(os.environ, {"KULMINE_STYLE": "off"}):
            self.assertEqual(self.piece("rules/writing.md")["switch"]["variable"], "KULMINE_STYLE")

    def test_the_map_names_the_pieces_that_stay_off_after_enable_all(self) -> None:
        self.assertEqual(self.map["stays_off"], [])
        for key in ("skills/config/SKILL.md", "all"):
            switches.turn(self.root, key, is_on=False)
        self.assertEqual(set(architecture.snapshot(self.root)["stays_off"]), {
            "skills/config/SKILL.md", "skills/config/issues.md", "skills/config/project-files.md", "skills/config/cloud-sessions.md"})

    def test_the_story_uses_pieces_in_the_moments_they_act_in(self) -> None:
        for step in self.map["story"]["steps"]:
            with self.subTest(step["says"]):
                self.assertIn(step["moment"], self.moments(step["file"]))
        moment_ids = {moment["id"] for moment in self.map["moments"]}
        self.assertLessEqual({end for way_back in self.map["returns"] for end in (way_back["from"], way_back["to"])},
                             moment_ids)

    def test_each_moment_has_the_words_that_follow_when_beside_a_file(self) -> None:
        self.assertEqual([moment["name"] for moment in self.map["moments"] if not moment.get("when")], [])

    def rules(self) -> dict[str, dict]:
        """Each rule on the map, by its id, as the project has it now."""
        rules = [rule for layer in architecture.snapshot(self.root)["layers"] for part in layer["parts"] for rule in part["rules"]]
        self.assertEqual(len({rule["id"] for rule in rules}), len(rules), "name each section with rules in one piece of app/architecture.json")
        return {rule["id"]: rule for rule in rules}

    def test_every_rule_of_the_hooks_is_on_the_map_once(self) -> None:
        ids_in_files = {rule_id for rules_file in hook_rules.rules_files() for rule_id in hook_rules.ids_in(str(rules_file.relative_to(PLUGIN)))}
        self.assertEqual(set(self.rules()), ids_in_files, "name the section in the `rules` of its hook in app/architecture.json")

    def test_a_rule_says_who_checks_it(self) -> None:
        rules = self.rules()
        for rule_id, files in (
                ("CHAT002", ["hooks/chat/limit_questions.py"]), ("PUSH001", ["hooks/git/install_push_check.py"]),
                ("APPROVAL001", ["hooks/context/deny_approval_writes.py"]), ("KB019", ["hooks/kb/deny_kb_writes.py"]),
                ("TASK001", ["hooks/schedules/require_skill_invocation.py"]), ("OFF001", ["hooks/disabled/block_disabled_pieces.py"])):
            with self.subTest(rule_id):
                self.assertEqual([check["file"] for check in rules[rule_id]["checks"]], files)
                self.assertEqual(rules[rule_id]["told_by"], files[0])
        self.assertEqual((rules["PUSH001"]["path"], rules["PUSH001"]["section"]), ("rules/git.md", "Git › Pushes"))

    def test_a_rule_is_off_once_the_project_disabled_each_of_its_checks(self) -> None:
        def ids_off() -> set[str]:
            return {rule_id for rule_id, rule in self.rules().items() if rule["is_off"]}
        self.assertEqual(ids_off(), set())
        switches.turn(self.root, "push_check", is_on=False)
        self.assertEqual(ids_off(), {"PUSH001", "PUSH002"})
        switches.turn(self.root, "kb_notes", is_on=False)
        self.assertEqual(ids_off(), {"PUSH001", "PUSH002", "KB020", "KB021", "KB022"})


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
            "docs/prices.md": "# Prices\n"})
        at_start, on_message, at_work = ["SessionStart", "SubagentStart"], ["UserPromptSubmit"], ["Tool"]
        for path, moments in {
                "CLAUDE.md": at_start, "AGENTS.md": at_start, "till/CLAUDE.md": at_work, ".claude/rules/tone.md": at_start,
                ".claude/rules/tests.md": at_work, ".claude/skills/stock/SKILL.md": at_work, ".claude/skills/close/SKILL.md": on_message,
                ".claude/agents/cashier.md": at_work, ".claude/commands/open.md": [*on_message, *at_work]}.items():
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
        self.assertIn("rules/judgment.md", paths)
        whole_map = architecture.snapshot(self.root)
        parts = [part for layer in whole_map["layers"] for part in layer["parts"]]
        managed = [path for part in parts for piece in part["pieces"] for path in piece["managed"]]
        self.assertEqual(sorted(managed), paths)
        self.assertEqual(sorted(self.own_pieces()), ["AGENTS.md", "CLAUDE.md"])

    def test_the_map_of_another_project_offers_none_of_kulmines_files(self) -> None:
        self.write(**{"rules/judgment.md": "- Mine.\n"})
        whole_map = architecture.snapshot(self.root)
        self.assertEqual([piece["managed"] for layer in whole_map["layers"] if not layer["is_project"] for part in layer["parts"]
                          for piece in part["pieces"] if piece["managed"]], [])
        self.assertEqual(list(self.own_pieces()), ["rules/judgment.md"])


if __name__ == "__main__":
    unittest.main()
