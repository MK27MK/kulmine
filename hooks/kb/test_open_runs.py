#!/usr/bin/env python3
"""The runs under way a new session hears about: each test runs the hook as Claude Code does, on a project in a temporary
folder. Run with `python3 -I -m unittest discover -s hooks/kb`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
TEMPLATE = HOOKS.parents[1] / "skills" / "self-improvement" / "skill-notes" / "run-state.md"
sys.path.insert(0, str(HOOKS))
import show_open_runs  # noqa: E402

STATE = "---\nskill: {skill}\nstatus: {status}\n---\n\n# {title}\n"


class OpenRuns(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.runs = self.project / show_open_runs.RUNS
        self.runs.mkdir(parents=True)

    def add_run(self, name: str, status: str = "open") -> None:
        (self.runs / f"{name}.md").write_text(STATE.format(skill="create-website", status=status, title=f"The {name} site"))

    def context(self, folder: Path | None = None, event_name: str = "SessionStart") -> str:
        """The context the hook adds to a session opened in `folder`, or an empty string."""
        hook_process = subprocess.run([sys.executable, "-I", str(HOOKS / "show_open_runs.py")], capture_output=True, text=True,
                                      input=json.dumps({"hook_event_name": event_name, "cwd": str(folder or self.project)}),
                                      check=True)
        return json.loads(hook_process.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_an_open_run_is_listed_with_its_title_and_its_skill_note(self) -> None:
        self.add_run("bakery")
        self.assertIn("- `.kulmine/runs/bakery.md`: The bakery site, by the skill note `create-website` in the KB", self.context())

    def test_a_session_in_a_subfolder_hears_about_the_run(self) -> None:
        self.add_run("bakery")
        subfolder = self.project / "src"
        subfolder.mkdir()
        self.assertIn("bakery.md", self.context(subfolder))

    def test_a_finished_run_and_a_file_without_a_status_are_left_out(self) -> None:
        self.add_run("bakery", status="done")
        (self.runs / "notes.md").write_text("# Notes\n")
        self.assertEqual(self.context(), "")

    def test_only_the_start_of_a_session_lists_the_runs(self) -> None:
        self.add_run("bakery")
        self.assertEqual(self.context(event_name="UserPromptSubmit"), "")

    def test_the_runs_past_the_limit_are_counted(self) -> None:
        for number in range(show_open_runs.MAX_LISTED_RUNS + 2):
            self.add_run(f"bakery-{number:02}")
        context = self.context()
        self.assertEqual(context.count("The bakery-"), show_open_runs.MAX_LISTED_RUNS)
        self.assertIn("- 2 more in `.kulmine/runs/`", context)

    def test_a_copy_of_the_template_is_an_open_run(self) -> None:
        (self.runs / "bakery.md").write_text(TEMPLATE.read_text())
        self.assertIn("bakery.md", self.context())

    def test_a_state_file_of_an_earlier_kulmine_is_listed_with_its_skill_note(self) -> None:
        old_runs = self.project / show_open_runs.OLD_RUNS
        old_runs.mkdir()
        (old_runs / "bakery.md").write_text("---\njob: meta-task/creare sito web\nstatus: open\n---\n# The bakery site\n")
        self.assertIn("- `.kulmine/jobs/bakery.md`: The bakery site, by the skill note `creare-sito-web` in the KB", self.context())


if __name__ == "__main__":
    unittest.main()
