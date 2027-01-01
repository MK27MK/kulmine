#!/usr/bin/env python3
"""Print the state of kulmine's part of the interface as JSON: the modules the project disabled (`hooks/switches.py`), and the
content of the row above the prompt (`show_row.tsx`), null outside a repository or with nothing left to draw.

    {"disabledModules": ["hooks/chat/hide_text_between_tools.tsx"],
     "row": {"nOfComments": {"pages": 2, "context": 0, "glossary": 1, "sessions": 0},
             "answers": [{"id": "3f9a1c0b7d2e", "quote": "The tests pass.", "comment": "Which ones?", "answer": "The cart's."}],
             "nextStep": {"key": "kb", "words": "Choose your notes folder", "screen": "/kb#settings", "request": "", "reason": "",
                          "nOfStepsLeft": 3},
             "settings": [{"key": "work_place", "name": "Work on", "option": "branch",
                           "options": [{"value": "branch", "label": "Branch"}, {"value": "main", "label": "Main"}]}]}}

`nOfComments` counts, for each place, the comments of the user on
this project that wait for the agent. `answers` holds the unread answers to the comments on the project's
sessions: the web app shows the answers to the other comments. `nextStep` is the step `kulmine setup` proposes. Once none
is left it is the part the project shows a `reason` for, or null. `settings` holds the project's choices of `hooks/settings.py`,
without the ones whose guide is off.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("hooks", "app")]
import corrections  # noqa: E402
import repository  # noqa: E402
import session_comments  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402
import switches  # noqa: E402

ROW, COMMENTS = "hooks/row/show_row.tsx", "hooks/row/comment_on_reply.tsx"
SOURCE_BY_PLACE = {"pages": "page", "context": "context", "glossary": "glossary", "sessions": "session"}


def n_of_comments_by_place(root: Path) -> dict[str, int]:
    """The number of comments that wait for the agent in the project whose checkout is `root`, by their place. A session in
    a worktree also counts the ones on the pages of the main checkout and on the project's other sessions."""
    waiting_comments = corrections.corrections(corrections.scope_of(root), is_waiting_only=True)
    # The comments on the pages kept in the KB and on the app's own screens belong to no project.
    n_of_comments_by_source = Counter(comment["id"].partition(":")[0] for comment in waiting_comments if comment["project"])
    return {place: n_of_comments_by_source[source] for place, source in SOURCE_BY_PLACE.items()}


def next_step(root: Path) -> dict | None:
    """The step of the setup to propose in the project whose checkout is `root`, or None when none is left."""
    try:
        state_by_key = setup.states(setup.Project(root), setup.STEP_PARTS)
        if settings.is_cloud_session():
            # The web app of a cloud session runs on the cloud computer, out of reach of the user's browser.
            state_by_key |= {part.key: setup.State(setup.NOT_NEEDED, "") for part in setup.STEP_PARTS if part.screen}
        step = setup.next_step(state_by_key)
    except Exception:
        # The setup reads configuration files a person can edit by hand. A mistake in one leaves the rest of the row.
        return None
    return step and {"key": step["key"], **step["action"], "reason": "", "nOfStepsLeft": step["n_of_steps_left"]}


def suggested_step(root: Path) -> dict | None:
    """The part of the setup the project whose checkout is `root` shows a reason for, in the form of a step."""
    try:
        project = setup.Project(root)
        suggested_part = setup.suggestion(project, setup.states(project, setup.SUGGESTED_PARTS))
    except Exception:
        # The same mistakes as in `next_step`.
        return None
    return suggested_part and {"key": suggested_part["key"], **suggested_part["action"], "reason": suggested_part["reason"],
                               "nOfStepsLeft": 0}


def shown_settings(root: Path) -> list[dict]:
    """The settings the user can change from the row, each with its options and the project's choice."""
    project_switches = switches.of_project(root)
    return [{"key": setting.key, "name": setting.name, "option": settings.chosen(setting.key, root),
             "options": [{"value": name, "label": option.label} for name, option in setting.options.items()]}
            for setting in settings.SETTINGS if project_switches.is_on(setting.guide)]


def row(root: Path, disabled_modules: list[str]) -> dict | None:
    """The content of the row in the project whose checkout is `root`: the answers belong to the comments on replies, and the rest to
    the row."""
    if {ROW, COMMENTS} <= set(disabled_modules):
        return None
    is_row_on = ROW not in disabled_modules
    return {"nOfComments": n_of_comments_by_place(root) if is_row_on else dict.fromkeys(SOURCE_BY_PLACE, 0),
            "answers": session_comments.unread_answers(root) if COMMENTS not in disabled_modules else [],
            "nextStep": (next_step(root) or suggested_step(root)) if is_row_on else None,
            "settings": shown_settings(root) if is_row_on else []}


def main() -> None:
    root, project_switches = repository.checkout(os.getcwd()), switches.of_project()
    disabled_modules = [key for key in switches.tree() if key.endswith(".tsx") and not project_switches.is_on(key)]
    print(json.dumps({"disabledModules": disabled_modules, "row": root and row(root, disabled_modules)}))


if __name__ == "__main__":
    main()
