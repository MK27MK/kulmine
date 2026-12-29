#!/usr/bin/env python3
"""Tell a new session which runs of a skill note are under way in the project, so it resumes them from their state files.

`SessionStart`: lists the state files in `.kulmine/runs/` of the checkout around the session's folder whose frontmatter
says `status: open`, each with its title and the skill note it follows. A run carries out a task with several phases, and its
state file holds the decisions taken, open and to review (`skills/self-improvement/skill-notes/run.md`). The files of an
earlier kulmine, `job: meta-task/create website` in `.kulmine/jobs/`, count too. Silent without an open run.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "app")]
import kb  # noqa: E402
import note_text  # noqa: E402
import settings  # noqa: E402
from repository import checkout  # noqa: E402

RUNS, OLD_RUNS = Path(".kulmine") / "runs", Path(".kulmine") / "jobs"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
FIELD = re.compile(r"^(skill|job|status):[ \t]*(.*?)[ \t]*$", re.M)
TITLE = re.compile(r"^# (.+)$", re.M)
MAX_LISTED_RUNS = 10
CONTEXT = ("Tasks under way in this project, each with the state file that records its decisions. When the user's message "
           "continues one, load `kulmine:self-improvement` and read the state file before you answer, and treat each "
           "decision it lists as taken as settled.\n{runs}")


def skill_of(fields: dict[str, str]) -> str:
    """The name of the skill note the run follows; a file of an earlier kulmine names its old path."""
    old_name = fields.get("job", "").removeprefix(f"{kb.OLD_SKILLS}/")
    return fields.get("skill") or note_text.skill_name(old_name)


def open_runs(root: Path) -> list[str]:
    """One line for each open run: the state file, its title and its skill note."""
    run_lines = []
    for state_file in [file for folder in (RUNS, OLD_RUNS) for file in sorted((root / folder).glob("*.md"))]:
        try:
            text = state_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        frontmatter = FRONTMATTER.match(text)
        field_by_name = {name: field.strip("\"'") for name, field in FIELD.findall(frontmatter[1])} if frontmatter else {}
        if field_by_name.get("status") != "open":
            continue
        title = TITLE.search(text)
        skill_note = f", by the skill note `{skill}` in the KB" if (skill := skill_of(field_by_name)) else ""
        run_lines.append(f"- `{state_file.relative_to(root).as_posix()}`: "
                         f"{title[1].strip() if title else state_file.stem}{skill_note}")
    return run_lines


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        folder = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    if payload.get("hook_event_name") != "SessionStart":
        return
    run_lines = open_runs(checkout(str(folder)) or settings.project(folder))
    if len(run_lines) > MAX_LISTED_RUNS:
        run_lines = [*run_lines[:MAX_LISTED_RUNS],
                     f"- {len(run_lines) - MAX_LISTED_RUNS} more in `{RUNS.as_posix()}/`"]
    if run_lines:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": CONTEXT.format(runs="\n".join(run_lines))}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
