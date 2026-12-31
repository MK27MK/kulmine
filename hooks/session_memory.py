"""The words of kulmine's hooks a session has already heard, so that a hook tells it a change once.

Each text is in `<name>/<session>` in the plugin's data folder.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# The disabled pieces the session knows of: their keys in `hooks/switches.py`, one per line.
DISABLED_PIECES = "disabled_pieces"


def memory_file(session: str, name: str) -> Path:
    data_folder = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data_folder / name / re.sub(r"[^\w-]", "_", session)


def recall(session: str, name: str) -> str | None:
    """The text the session last heard, None for a session without one."""
    try:
        return memory_file(session, name).read_text(encoding="utf-8")
    except OSError:
        return None


def remember(session: str, name: str, text: str) -> bool:
    """Whether the text was saved: one that can't be saved would be told again on every message."""
    try:
        memory_file(session, name).parent.mkdir(parents=True, exist_ok=True)
        memory_file(session, name).write_text(text, encoding="utf-8")
    except OSError:
        return False
    return True


def known_disabled_pieces(session: str) -> set[str] | None:
    """The disabled pieces the session knows of, None for a session that never heard of any."""
    keys = recall(session, DISABLED_PIECES)
    return None if keys is None else set(keys.split())


def remember_disabled_pieces(session: str, keys: set[str]) -> bool:
    return remember(session, DISABLED_PIECES, "\n".join(sorted(keys)))
