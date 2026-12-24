#!/usr/bin/env python3
"""Tell the user once that connecting an Obsidian vault keeps what they learn across sessions.

`SessionStart`: with no vault connected and no earlier suggestion recorded (`vault_suggested` in kulmine's config),
shows the user a `systemMessage` on `kulmine vault connect` and records it, so it never shows again. Silent with
`KULMINE_STYLE=off`, and in a cloud session, whose vault the project's config names (`app/cloud_vault.py`).
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import vault  # noqa: E402

MESSAGE = ("kulmine: connect your Obsidian vault with `kulmine vault connect`, and every session reads your notes "
           "on the subject at hand and proposes new ones for you to save.")


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off" or os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    config = vault.read_config()
    if payload.get("hook_event_name") != "SessionStart" or vault.connected() is not None or config.get("vault_suggested"):
        return
    config["vault_suggested"] = True
    try:
        vault.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        vault.CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    except OSError:
        return
    print(json.dumps({"systemMessage": MESSAGE}))


if __name__ == "__main__":
    main()
