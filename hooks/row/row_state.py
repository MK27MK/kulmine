#!/usr/bin/env python3
"""Print what kulmine's row above the prompt shows (`show_row.tsx`) as JSON, or nothing outside a repository.

    {"verification": {"choice": "auto", "hasSkill": true, "isSwitchedOff": false},
     "nOfComments": {"pages": 2, "context": 0, "glossary": 1}}

`verification` is null while the project's verifier is off. `nOfComments` counts, for each place of the web app, the
comments of the user on this project that wait for the agent.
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
from require_verification import verification_state  # noqa: E402

SOURCE_BY_PLACE = {"pages": "page", "context": "context", "glossary": "glossary"}


def n_of_comments_by_place(root: Path) -> dict[str, int]:
    """The number of comments that wait for the agent in the project whose checkout is `root`, by their place in the web
    app. A session in a worktree also counts the ones on the pages of the main checkout."""
    waiting_comments = corrections.corrections(corrections.scope_of(root), is_waiting_only=True)
    # The comments on the pages kept in the KB and on the app's own screens belong to no project.
    n_of_comments_by_source = Counter(comment["id"].partition(":")[0] for comment in waiting_comments if comment["project"])
    return {place: n_of_comments_by_source[source] for place, source in SOURCE_BY_PLACE.items()}


def main() -> None:
    root = repository.checkout(os.getcwd())
    if root is not None:
        print(json.dumps({"verification": verification_state(root), "nOfComments": n_of_comments_by_place(root)}))


if __name__ == "__main__":
    main()
