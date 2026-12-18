#!/usr/bin/env python3
"""Tell the agent which language each kind of text it writes takes.

The languages are the project's three (`language` in `.kulmine/config.json`, read by `pages.py`): issues in the
tracker's, committed work in the work language, chat and pages in the chat's. `UserPromptSubmit` injects them on every
user message; `SubagentStart` into every subagent. Silent with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "pages" / "scripts"))
import pages  # noqa: E402

EVENTS = {"UserPromptSubmit", "SubagentStart"}


def project(start: Path) -> Path:
    """The nearest folder, from `start` upwards, with `.kulmine/config.json`; `start` itself when there is none."""
    for folder in (start, *start.parents):
        if (folder / ".kulmine" / "config.json").is_file():
            return folder
    return start


def languages(cwd: Path) -> str:
    try:
        language_by_kind = pages.config(project(cwd))["language"]
    except (OSError, ValueError):
        language_by_kind = pages.LANGUAGES
    chat = ("the language of the user's last message" if language_by_kind["chat"] == "adaptive"
            else f'`{language_by_kind["chat"]}`')
    return (f"Languages: chat and pages in {chat}; issue tracker (titles, descriptions, comments) in "
            f'`{language_by_kind["tracker"]}`; produced work (code, comments, docs, commits, PRs) in '
            f'`{language_by_kind["work"]}`. The chat keeps its language even right after you read docs, diffs or tool '
            f'output in another one.')


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "")
        cwd = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    if event in EVENTS:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": languages(cwd)}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
