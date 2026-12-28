#!/usr/bin/env python3
"""Tell a new session which jobs of the project are under way, so it resumes them from their state files.

`SessionStart`: lists the state files in `.kulmine/jobs/` of the checkout around the session's folder whose frontmatter
says `status: open`, each with its title and the map it follows. A job is work with several phases, and its state file holds
the decisions taken, open and to review (`skills/self-improvement/jobs/job.md`). Silent without an open job.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402
from repository import checkout  # noqa: E402

JOBS = Path(".kulmine") / "jobs"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
FIELD = re.compile(r"^(job|status):[ \t]*(.*?)[ \t]*$", re.M)
TITLE = re.compile(r"^# (.+)$", re.M)
MAX_LISTED_JOBS = 10
CONTEXT = ("Jobs under way in this project, each with the state file that records its decisions. When the user's message "
           "continues one, load `kulmine:self-improvement` and read the state file before you answer, and treat each "
           "decision it lists as taken as settled.\n{jobs}")


def open_jobs(root: Path) -> list[str]:
    """One line for each open job: the state file, its title and its map."""
    job_lines = []
    for state_file in sorted((root / JOBS).glob("*.md")):
        try:
            text = state_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        frontmatter = FRONTMATTER.match(text)
        field_by_name = {name: field.strip("\"'") for name, field in FIELD.findall(frontmatter[1])} if frontmatter else {}
        if field_by_name.get("status") != "open":
            continue
        title = TITLE.search(text)
        job_map = f", by the map `{field_by_name['job']}` in the KB" if field_by_name.get("job") else ""
        job_lines.append(f"- `{(JOBS / state_file.name).as_posix()}`: "
                         f"{title[1].strip() if title else state_file.stem}{job_map}")
    return job_lines


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        folder = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    if payload.get("hook_event_name") != "SessionStart":
        return
    job_lines = open_jobs(checkout(str(folder)) or settings.project(folder))
    if len(job_lines) > MAX_LISTED_JOBS:
        job_lines = [*job_lines[:MAX_LISTED_JOBS],
                     f"- {len(job_lines) - MAX_LISTED_JOBS} more in `{JOBS.as_posix()}/`"]
    if job_lines:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": CONTEXT.format(jobs="\n".join(job_lines))}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
