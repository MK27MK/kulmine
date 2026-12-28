"""The scheduled task finds the skill through a command in its prompt. If the command broke, no run would find it, and
nobody would notice."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "SKILL.md"
KULMINE = SKILL.parents[2] / "bin" / "kulmine"


class ScheduleTest(unittest.TestCase):
    def test_the_command_in_the_prompt_prints_the_skill(self):
        text = SKILL.read_text(encoding="utf-8")
        command = re.search(r"^> .*?Run `(cat .+?)` and follow", text, re.M)[1]
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "kulmine"
            link.symlink_to(KULMINE)
            for programs in (KULMINE.parent, link.parent):
                with self.subTest(programs=programs):
                    environment = {**os.environ, "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}"}
                    printed = subprocess.run(["sh", "-c", command], env=environment, capture_output=True,
                                             encoding="utf-8").stdout
                    self.assertEqual(printed, text)


if __name__ == "__main__":
    unittest.main()
