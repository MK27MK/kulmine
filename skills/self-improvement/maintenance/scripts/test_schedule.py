"""The scheduled task finds its instructions through its prompt. If the prompt broke, no run would find them, and nobody would
notice."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

INSTRUCTIONS = Path(__file__).resolve().parents[1] / "maintenance.md"
PLUGIN = INSTRUCTIONS.parents[3]
KULMINE = PLUGIN / "bin" / "kulmine"


class ScheduleTest(unittest.TestCase):
    def assert_prints_the_instructions(self, command: str) -> None:
        """With the plugin's own folder in the PATH, and with a link to its program in another one."""
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "kulmine"
            link.symlink_to(KULMINE)
            for programs in (KULMINE.parent, link.parent):
                with self.subTest(programs=programs):
                    environment = {**os.environ, "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}"}
                    printed_text = subprocess.run(["sh", "-c", command], env=environment, capture_output=True,
                                                  encoding="utf-8").stdout
                    self.assertEqual(printed_text, INSTRUCTIONS.read_text(encoding="utf-8"))

    def test_the_setup_recognizes_the_prompt(self):
        text = (PLUGIN / "skills" / "config" / "scheduled-tasks.md").read_text(encoding="utf-8")
        prompt = re.search(r"^\| Maintenance \|.+?\| `(.+?)` \|", text, re.M)[1]
        self.assertIn(f'MAINTENANCE_INVOCATION = "{prompt}"', (PLUGIN / "app" / "setup.py").read_text(encoding="utf-8"))

    def test_a_task_created_before_the_merge_of_the_skills_finds_the_instructions(self):
        """Its prompt prints the file of the `maintenance` skill, whose text names the command that prints the instructions."""
        text = (PLUGIN / "skills" / "maintenance" / "SKILL.md").read_text(encoding="utf-8")
        self.assert_prints_the_instructions(re.search(r"^cat .+$", text, re.M)[0])


if __name__ == "__main__":
    unittest.main()
