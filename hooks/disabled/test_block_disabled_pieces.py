#!/usr/bin/env python3
"""The hook that holds back what the user disabled: skills, subagents, the files of kulmine an agent opens, and slash commands. Run
with `python3 -I -m unittest discover -s hooks/disabled`."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import switches  # noqa: E402

PLUGIN = switches.PLUGIN
SKILLS = sorted(key for key in switches.tree() if key.endswith("/SKILL.md"))
FILES_IN_SKILLS = sorted(key for key in switches.tree() if switches.tree()[key].needs)


class DisabledPieces(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        self.root.mkdir()

    def answer(self, event: str, **fields: object) -> dict:
        printed_json = subprocess.run(
            [sys.executable, str(HERE.parent / "run_hook.py"), "disabled/block_disabled_pieces.py"], cwd=self.root,
            input=json.dumps({"hook_event_name": event, "cwd": str(self.root), **fields}), capture_output=True, text=True, check=True,
            env={**{name: text for name, text in os.environ.items() if name not in switches.KEYS_BY_VARIABLE},
                 "CLAUDE_PLUGIN_DATA": str(self.root.parent / "plugin-data")}).stdout
        return json.loads(printed_json or "{}")

    def denial(self, tool_name: str, **tool_input: object) -> str:
        """The reason the agent reads when a call is denied, "" when the call goes through."""
        decision = self.answer("PreToolUse", tool_name=tool_name, tool_input=tool_input).get("hookSpecificOutput", {})
        self.assertIn(decision.get("permissionDecision"), ("deny", None))
        return decision.get("permissionDecisionReason", "")

    def test_the_agent_starts_no_disabled_skill(self) -> None:
        self.assertGreater(len(SKILLS), 10)
        switches.turn(self.root, "skills/pages/SKILL.md", is_on=False)
        for file in SKILLS:
            skill = f"kulmine:{Path(file).parent.name}"
            with self.subTest(skill):
                self.assertEqual("OFF001" in self.denial("Skill", skill=skill), file == "skills/pages/SKILL.md")
        switches.turn(self.root, "all", is_on=False)
        for file in SKILLS:
            self.assertIn("the user disabled the skill", self.denial("Skill", skill=f"kulmine:{Path(file).parent.name}").lower())

    def test_a_skill_of_the_same_name_from_another_place_goes_through(self) -> None:
        switches.turn(self.root, "all", is_on=False)
        for skill in ("pages", "office:pages", "deploy", ""):
            self.assertEqual(self.denial("Skill", skill=skill), "")

    def test_the_agent_starts_no_disabled_subagent(self) -> None:
        self.assertEqual(self.denial("Agent", subagent_type="kulmine:verifier"), "")
        switches.turn(self.root, "layer:verification", is_on=False)
        self.assertIn("the subagent `kulmine:verifier`", self.denial("Agent", subagent_type="kulmine:verifier"))
        for subagent in ("Explore", "verifier", None):
            self.assertEqual(self.denial("Agent", subagent_type=subagent), "")

    def test_the_agent_opens_no_file_of_a_disabled_piece(self) -> None:
        for file in FILES_IN_SKILLS:
            with self.subTest(file):
                self.assertEqual(self.denial("Read", file_path=str(PLUGIN / file)), "")
                switches.turn(self.root, file, is_on=False)
                self.assertIn(f"`{file}`", self.denial("Read", file_path=str(PLUGIN / file)))
                for command in (f"cat {PLUGIN / file}", f"cd {PLUGIN} && head -40 {file}", f"sed -n 1,20p '{PLUGIN / file}' | wc -l"):
                    self.assertIn(f"`{file}`", self.denial("Bash", command=command))
                self.assertEqual(self.denial("Read", file_path=str(PLUGIN / "skills/config/setup.md")), "")
                switches.turn(self.root, file, is_on=True)

    def test_a_link_to_kulmines_folder_leads_to_the_same_files(self) -> None:
        switches.turn(self.root, "skills/config/issues.md", is_on=False)
        (self.root / "kulmine").symlink_to(PLUGIN)
        self.assertTrue(self.denial("Read", file_path=str(self.root / "kulmine/skills/config/issues.md")))

    def test_the_other_files_of_a_disabled_skill_stay_unread_too(self) -> None:
        switches.turn(self.root, "skills/config/SKILL.md", is_on=False)
        for file in ("SKILL.md", "setup.md", "issues.md"):
            self.assertTrue(self.denial("Read", file_path=str(PLUGIN / "skills/config" / file)), file)
        self.assertEqual(self.denial("Read", file_path=str(PLUGIN / "skills/config/scripts/linear.py")), "")

    def test_work_on_another_checkout_of_kulmine_goes_through(self) -> None:
        switches.turn(self.root, "all", is_on=False)
        copy = self.root / "skills" / "config" / "issues.md"
        copy.parent.mkdir(parents=True)
        shutil.copy(PLUGIN / "skills/config/issues.md", copy)
        self.assertEqual(self.denial("Read", file_path=str(copy)), "")
        self.assertEqual(self.denial("Bash", command="cat skills/config/issues.md"), "")

    def test_a_command_that_only_names_a_file_goes_through(self) -> None:
        switches.turn(self.root, "all", is_on=False)
        file = PLUGIN / "skills/config/issues.md"
        for command in (f"git -C {PLUGIN} log --oneline -- {file}", f"ls {file.parent}", "echo skills/config/issues.md", "cat <<'EOF'\nskills/\nEOF"):
            self.assertEqual(self.denial("Bash", command=command), "", command)

    def test_a_disabled_command_stops_before_it_reaches_the_agent(self) -> None:
        for command, key in (("kulmine:critique", "skills/critique/SKILL.md"), ("kulmine:cloud-sessions", "skills/config/cloud-sessions.md"),
                             ("kulmine:setup", "skills/config/SKILL.md"), ("kulmine:context-review", "part:context")):
            with self.subTest(command):
                self.assertEqual(self.answer("UserPromptExpansion", command_name=command), {})
                switches.turn(self.root, key, is_on=False)
                answer = self.answer("UserPromptExpansion", command_name=command)
                self.assertEqual(answer["decision"], "block")
                self.assertIn(f"/{command} is disabled in shop", answer["reason"])
                switches.turn(self.root, key, is_on=True)
        self.assertEqual(self.answer("UserPromptExpansion", command_name="deploy"), {})

    def test_the_hook_is_registered_for_each_way_in(self) -> None:
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        matchers = {(event, entry["matcher"], hook.get("if", "")) for event, entries in hooks.items() for entry in entries
                    for hook in entry["hooks"] if "block_disabled_pieces.py" in hook["command"]}
        self.assertEqual(matchers, {("UserPromptExpansion", "^kulmine:", ""), ("PreToolUse", "Skill|Agent|Task", ""),
                                    ("PreToolUse", "Read", "Read(//**/skills/**)"), ("PreToolUse", "Bash", "Bash(*skills/*)")})
        # The filters of the last two let through every file the agent opens.
        self.assertTrue(all(re.match(r"skills/", file) for file in (*FILES_IN_SKILLS, *SKILLS)))


if __name__ == "__main__":
    unittest.main()
