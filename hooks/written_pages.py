"""The pages a shell command wrote, given to the checks of `Edit` and `Write` as calls of `Write`.

A script the agent keeps in a temporary folder can build a page, and no check before the call can read the script's
output. Every page then goes through `pages.py stamp`, a command that writes it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
for folder in (HOOKS, HOOKS / "git", HOOKS.parent / "app"):
    sys.path.insert(0, str(folder))
import page_data  # noqa: E402
from note_commits import command_start  # noqa: E402
from repository import checkouts_of  # noqa: E402

STAMP = "pages.py"


def pages_written_by(event: dict) -> list[Path]:
    """The kulmine pages this `Bash` call wrote: the ones it names, and with `pages.py` in it every page, since a loop or a
    glob names none in full."""
    command = str((event.get("tool_input") or {}).get("command") or "")
    if ".html" not in command and STAMP not in command:
        return []
    pages = {page for root in checkouts_of(command, str(event.get("cwd") or os.getcwd()))
             for page_folder in page_data.FOLDER_BY_PREFIX.values()
             for page in (root / page_folder).rglob("*.html") if STAMP in command or page.name in command}
    if not pages:
        return []
    start = command_start(event)
    return sorted(page for page in pages if page.stat().st_mtime >= start)


def with_page_writes(event: dict) -> list[dict]:
    """The event of a `Bash` call that wrote pages, turned into the event of a `Write` call for each page. Any other event
    comes back alone and unchanged."""
    pages = pages_written_by(event) if event.get("tool_name") == "Bash" else []
    return [{**event, "tool_name": "Write", "tool_response": {},
             "tool_input": {"file_path": str(page), "content": page.read_text(encoding="utf-8", errors="replace")}}
            for page in pages] or [event]
