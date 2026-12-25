#!/usr/bin/env python3
"""Tell the user once that connecting a KB keeps what they learn across sessions.

`SessionStart`: with no KB connected and no earlier suggestion recorded (`kb_suggested` in kulmine's config),
shows the user a `systemMessage` on `kulmine kb connect` and records it, so it never shows again. Silent in a
cloud session, whose KB the project's config names (`app/cloud_kb.py`).
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402

MESSAGE = ("kulmine: connect your KB (knowledge base), your folder of markdown notes, with `kulmine kb connect`, and every "
           "session reads the ones on the subject at hand and proposes new ones for you to save.")


def main() -> None:
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    config = kb.read_config()
    if payload.get("hook_event_name") != "SessionStart" or kb.connected() is not None or config.get("kb_suggested"):
        return
    config["kb_suggested"] = True
    try:
        kb.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        kb.CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    except OSError:
        return
    print(json.dumps({"systemMessage": MESSAGE}))


if __name__ == "__main__":
    main()
