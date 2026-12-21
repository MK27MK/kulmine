#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the rules no hook can check, and the chat rules.

A rule a hook can check lives in that hook's `rules.md`. The guides are the files in `rules/`, which govern the agent's
work and decisions. `SessionStart` injects them into the main session, at start and again after a compaction, together
with the chat rules (`CHAT`): the Stop hook's model check reads every final reply against them, and an agent that writes the reply
without having read them gets it sent back on most turns. `SubagentStart` injects the guides into every subagent, which
has a system prompt of its own and writes no chat reply to the user.

In a cloud session (`CLAUDE_CODE_REMOTE`), where the model checks do not run, both also inject the rules those checks
hold (`JUDGED`), so the agent meets them up front instead. Silent with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "rules"
CHAT = ROOT / "hooks" / "chat" / "rules.md"
JUDGED = [CHAT, ROOT / "hooks" / "writing" / "rules.md"]
EVENTS = {"SessionStart", "SubagentStart"}


def rules(is_cloud: bool = False, is_main_session: bool = False) -> str:
    """Every guide in `rules/`, in name order; in the main session the chat rules too, and in a cloud session every
    rule the model checks hold."""
    files = sorted(RULES.glob("*.md")) + (JUDGED if is_cloud else [CHAT] if is_main_session else [])
    return "\n\n".join(rule.read_text(encoding="utf-8").strip() for rule in files)


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        event = json.load(sys.stdin).get("hook_event_name", "")
    except (OSError, ValueError, AttributeError):
        return
    if event not in EVENTS:
        return
    guides = rules(os.environ.get("CLAUDE_CODE_REMOTE") == "true", is_main_session=event == "SessionStart")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
