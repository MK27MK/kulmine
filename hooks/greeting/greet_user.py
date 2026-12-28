#!/usr/bin/env python3
"""Tell the user, once per project, that kulmine is on, its use to them and the number of steps left to set it up.

`SessionStart`: the first new session of a project with a step left shows a `systemMessage` that names the step the row
above the prompt proposes (`row/row_state.py`), and the user's config records the project under `setup.greeted_projects`.
Silent in a cloud session, where that config is out of reach, and in a subagent's session, out of the user's sight.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("hooks", "hooks/row", "app")]
import kb  # noqa: E402
import repository  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402
from row_state import next_step  # noqa: E402

# The keys that lead, in the user's config, to the paths of the greeted projects.
PATH_TO_GREETED = ("setup", "greeted_projects")


def greeting(project_name: str, step: dict) -> str:
    if step["nOfStepsLeft"] == 1:
        steps_left = f"One step remains, \"{step['words']}\", above the prompt."
    else:
        steps_left = f"{step['nOfStepsLeft']} steps remain, and the first one, \"{step['words']}\", is above the prompt."
    return (f"kulmine is on in {project_name}. Claude checks its work before you see it, and builds on your project's direction, "
            f"your notes and your issues once you set them up. {steps_left} You can also type /kulmine:config.")


def first_greeting(folder: str) -> str | None:
    """The greeting for the project around `folder`, now recorded as greeted, or None for a project without one."""
    root = repository.checkout(folder)
    if root is None:
        return None
    project = repository.main_checkout(str(root)) or root
    config = kb.read_config()
    greeted_projects = setup.texts_at(config, PATH_TO_GREETED)
    step = None if str(project) in greeted_projects else next_step(root)
    if step is None:
        return None
    try:
        kb.save_config(setup.with_texts_at(config, PATH_TO_GREETED, [*greeted_projects, str(project)]))
    except (OSError, kb.Invalid):
        # A project no config can record would get the greeting at each session.
        return None
    return greeting(project.name, step)


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    if event.get("source") != "startup" or event.get("agent_id") or settings.is_cloud_session():
        return
    message = first_greeting(event.get("cwd") or str(Path.cwd()))
    if message:
        print(json.dumps({"systemMessage": message}))


if __name__ == "__main__":
    main()
