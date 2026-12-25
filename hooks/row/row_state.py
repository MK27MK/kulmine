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
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("hooks", "hooks/verify", "app", "skills/context-review/scripts")]
import approvals  # noqa: E402
import page_data  # noqa: E402
import repository  # noqa: E402
from require_verification import verification_state  # noqa: E402


def waiting_comments(root: Path) -> dict[str, int]:
    """The number of comments that wait for the agent in the project whose checkout is `root`, by their place in the web
    app. A session in a worktree also counts the ones on the pages of the main checkout."""
    project_folders = {root, repository.main_checkout(str(root))}
    pages = [thread["page"] for thread in page_data.comment_threads()]
    store = approvals.Store(root)
    glossary_comments = store.read()["glossary"]["comments"]
    return {"pages": sum(not project_folders.isdisjoint(Path(page).parents) for page in pages),
            "context": len(store.open_comments()),
            "glossary": sum(comment["by"] == "user" and not comment["resolved"] for comment in glossary_comments)}


def main() -> None:
    root = repository.checkout(os.getcwd())
    if root is not None:
        print(json.dumps({"verification": verification_state(root), "nOfComments": waiting_comments(root)}))


if __name__ == "__main__":
    main()
