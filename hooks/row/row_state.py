#!/usr/bin/env python3
"""Print the content of kulmine's row above the prompt (`show_row.tsx`) as JSON, or nothing outside a repository.

    {"verification": {"choice": "auto", "isSwitchedOff": false},
     "nOfComments": {"pages": 2, "context": 0, "glossary": 1, "sessions": 0},
     "answers": [{"id": "3f9a1c0b7d2e", "quote": "The tests pass.", "comment": "Which ones?", "answer": "The cart's."}],
     "nextStep": {"key": "kb", "words": "Choose your notes folder", "screen": "/kb#settings", "request": "", "reason": "",
                  "nOfStepsLeft": 3}}

`verification` holds the project's choice and the switch of the session. `nOfComments` counts, for each place, the comments of the user on
this project that wait for the agent. `answers` holds the unread answers to the comments on the project's
sessions: the web app shows the answers to the other comments. `nextStep` is the step `kulmine setup` proposes. Once none
is left it is the part the project shows a `reason` for, or null.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("hooks", "hooks/verify", "app")]
import corrections  # noqa: E402
import repository  # noqa: E402
import session_comments  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402
from require_verification import verification_state  # noqa: E402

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


def main() -> None:
    root = repository.checkout(os.getcwd())
    if root is not None:
        print(json.dumps({"verification": verification_state(), "nOfComments": n_of_comments_by_place(root),
                          "answers": session_comments.unread_answers(root), "nextStep": next_step(root) or suggested_step(root)}))


if __name__ == "__main__":
    main()
