#!/usr/bin/env python3
"""The user's comments on the agent's replies in a Claude Code session, written from kulmine's row above the prompt
(`hooks/row/comment_on_reply.tsx`), and the agent's answers, which the user reads there.

They are in `session-comments.json`, in the app's own folder (`$KULMINE_APP_HOME`) outside every repository, since a session may be private, in the
two collections of a page's store: `comments` and `replies`. `corrections.py` lists the comments and writes the answers.

    session_comments.py add             save the comment on the standard input, {"quote": ..., "text": ...}, for the
                                        session with the id in $CLAUDE_CODE_SESSION_ID and the project around the
                                        current folder
    session_comments.py mark-read ID    take the answer to comment ID out of the ones to read

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import corrections  # noqa: E402
import page_data  # noqa: E402
import repository  # noqa: E402

STORE = "session-comments.json"


def with_every_collection(state: dict) -> dict[str, dict]:
    return {collection: dict(state.get(collection) or {}) for collection in ("comments", "replies")}


def changed_state():
    """The two collections, to change in a `with` block that saves them at its end."""
    return page_data.changed_json(STORE, with_every_collection)


def comments() -> list[dict]:
    """Every comment, oldest first, each with its `id` and its `thread`."""
    state = with_every_collection(page_data.stored_json(STORE))
    return [{**comment, "id": comment_id,
             "thread": [{part: turn[part] for part in ("role", "text", "at")} for turn in page_data.thread(state, comment_id)]}
            for comment_id, comment in state["comments"].items()]


def is_waiting(comment: dict) -> bool:
    return comment["thread"][-1]["role"] != "agent"


def add(checkout: Path, session: str, quote: str, text: str) -> str:
    """Save the user's comment on `quote`, a reply of the agent in the session or a passage of it, and return its id."""
    if not (session and quote.strip() and text.strip()):
        raise corrections.Invalid("a comment needs a session, a quote and a text")
    comment_id = uuid.uuid4().hex[:12]
    with changed_state() as state:
        state["comments"][comment_id] = {"project": str(corrections.main_folder(checkout)), "session": session,
                                         "quote": quote.strip(), "text": text.strip(), "at": corrections.now()}
    return comment_id


def answer(comment_id: str, text: str) -> bool:
    """Write the agent's answer and return whether the comment exists."""
    with changed_state() as state:
        if comment_id not in state["comments"]:
            return False
        state["replies"][uuid.uuid4().hex[:12]] = {"comment": comment_id, "role": "agent", "text": text, "at": corrections.now()}
        state["comments"][comment_id]["is_answer_read"] = False
    return True


def unread_answers(checkout: Path) -> list[dict]:
    """The comments on the sessions of the project whose answer is unread."""
    project = str(corrections.main_folder(checkout))
    return [{"id": comment["id"], "quote": comment["quote"], "comment": comment["text"],
             "answer": "\n\n".join(turn["text"] for turn in comment["thread"] if turn["role"] == "agent")}
            for comment in comments()
            if comment["project"] == project and not is_waiting(comment) and not comment["is_answer_read"]]


def mark_read(comment_id: str) -> None:
    with changed_state() as state:
        if comment_id not in state["comments"]:
            raise corrections.Invalid(f"no comment {comment_id}")
        state["comments"][comment_id]["is_answer_read"] = True


def main(argv: list[str]) -> int:
    try:
        if argv == ["add"]:
            comment = json.load(sys.stdin)
            checkout = repository.checkout(os.getcwd()) or Path.cwd()
            print(add(checkout, os.environ.get("CLAUDE_CODE_SESSION_ID", ""), comment["quote"], comment["text"]))
        elif len(argv) == 2 and argv[0] == "mark-read":
            mark_read(argv[1])
        else:
            print((__doc__ or "").strip(), file=sys.stderr)
            return 2
    except (ValueError, KeyError, OSError) as error:
        print(f"kulmine: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
