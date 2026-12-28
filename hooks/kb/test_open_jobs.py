#!/usr/bin/env python3
"""The jobs under way a new session hears about: each test runs the hook as Claude Code does, on a project in a temporary
folder. Run with `python3 -I -m unittest discover -s hooks/kb`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
TEMPLATE = HOOKS.parents[1] / "skills" / "self-improvement" / "jobs" / "job-state.md"
sys.path.insert(0, str(HOOKS))
import show_open_jobs  # noqa: E402

STATE = "---\njob: {job_map}\nstatus: {status}\n---\n\n# {title}\n"


class OpenJobs(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.jobs = self.project / show_open_jobs.JOBS
        self.jobs.mkdir(parents=True)

    def add_job(self, name: str, status: str = "open") -> None:
        (self.jobs / f"{name}.md").write_text(STATE.format(job_map="website", status=status, title=f"The {name} site"))

    def context(self, folder: Path | None = None, event_name: str = "SessionStart") -> str:
        """The context the hook adds to a session opened in `folder`, or an empty string."""
        hook_process = subprocess.run([sys.executable, "-I", str(HOOKS / "show_open_jobs.py")], capture_output=True, text=True,
                                      input=json.dumps({"hook_event_name": event_name, "cwd": str(folder or self.project)}),
                                      check=True)
        return json.loads(hook_process.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_an_open_job_is_listed_with_its_title_and_its_map(self) -> None:
        self.add_job("bakery")
        self.assertIn("- `.kulmine/jobs/bakery.md`: The bakery site, by the map `website` in the KB", self.context())

    def test_a_session_in_a_subfolder_hears_about_the_job(self) -> None:
        self.add_job("bakery")
        subfolder = self.project / "src"
        subfolder.mkdir()
        self.assertIn("bakery.md", self.context(subfolder))

    def test_a_finished_job_and_a_file_without_a_status_are_left_out(self) -> None:
        self.add_job("bakery", status="done")
        (self.jobs / "notes.md").write_text("# Notes\n")
        self.assertEqual(self.context(), "")

    def test_only_the_start_of_a_session_lists_the_jobs(self) -> None:
        self.add_job("bakery")
        self.assertEqual(self.context(event_name="UserPromptSubmit"), "")

    def test_the_jobs_past_the_limit_are_counted(self) -> None:
        for number in range(show_open_jobs.MAX_LISTED_JOBS + 2):
            self.add_job(f"bakery-{number:02}")
        context = self.context()
        self.assertEqual(context.count("The bakery-"), show_open_jobs.MAX_LISTED_JOBS)
        self.assertIn("- 2 more in `.kulmine/jobs/`", context)

    def test_a_copy_of_the_template_is_an_open_job(self) -> None:
        (self.jobs / "bakery.md").write_text(TEMPLATE.read_text())
        self.assertIn("bakery.md", self.context())


if __name__ == "__main__":
    unittest.main()
