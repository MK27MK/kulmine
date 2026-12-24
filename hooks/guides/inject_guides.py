#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the rules no hook can check, the chat rules and the ones on commits.

A rule a hook can check lives in that hook's `rules.md`. The guides are the files in `rules/`, which govern the agent's
work and decisions, and the one in `rules/solutions/` for the kind of solution the project chose (`solutions` in
`hooks/settings.py`). The vault's guide (`KB_GUIDE`) stays out of a project that turned the user's notes off.

- `SessionStart` injects them into the main session, at start and again after a compaction, together with the chat
  rules (`CHAT`): the Stop hook's model check reads every final reply against them, and an agent that writes the reply
  without having read them gets it sent back on most turns. The rules on commits (`COMMITS`) come along for the same
  reason, in a git repository whose project keeps them on.
- `SubagentStart` injects the guides into every subagent, which has a system prompt of its own and writes no chat
  reply to the user.
- `UserPromptSubmit` injects the guide on solutions again when the project's choice changed since the session last
  received it (`solutions/<session>` in the plugin's data folder), so the user's switch reaches an open session.

In a cloud session (`CLAUDE_CODE_REMOTE`), where the model checks do not run, the first two also inject the rules those
checks hold (`JUDGED`), so the agent meets them up front instead. Silent with `KULMINE_STYLE=off`.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hooks"))
import settings  # noqa: E402
from repository import checkout  # noqa: E402

RULES = ROOT / "rules"
KB_GUIDE = RULES / "vault.md"
CHAT = ROOT / "hooks" / "chat" / "rules.md"
COMMITS = ROOT / "hooks" / "git" / "rules.md"
JUDGED = [CHAT, ROOT / "hooks" / "writing" / "rules.md"]
NEW_SOLUTIONS = ("The user changed the kind of solution this project wants. From this message on, the rules below replace "
                 "the ones on solutions you received before.\n\n{guide}")


def text(guide: Path) -> str:
    return guide.read_text(encoding="utf-8").strip()


def solutions_guide(solutions: str) -> Path:
    return RULES / "solutions" / f"{solutions}.md"


def rules(folder: Path, is_cloud: bool = False, is_main_session: bool = False) -> str:
    """Every guide for the project around `folder`; in the main session the rules on commits and the chat rules too, and
    in a cloud session every rule the model checks hold."""
    guides = [guide for guide in sorted(RULES.glob("*.md")) if guide != KB_GUIDE or settings.is_on("kb_notes", folder)]
    guides.append(solutions_guide(settings.chosen("solutions", folder)))
    if is_main_session and settings.is_on("commits", folder) and checkout(str(folder)):
        guides.append(COMMITS)
    return "\n\n".join(text(guide) for guide in guides + (JUDGED if is_cloud else [CHAT] if is_main_session else []))


def heard_file(session: str) -> Path:
    """The file with the kind of solution the session last received the guide for."""
    data_folder = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data_folder / "solutions" / re.sub(r"[^\w-]", "_", session)


def new_solutions(session: str, folder: Path) -> str:
    """The guide on solutions when the project's choice differs from the one the session last heard, "" otherwise."""
    solutions = settings.chosen("solutions", folder)
    try:
        heard = heard_file(session).read_text(encoding="utf-8")
    except OSError:
        heard = settings.SETTING_BY_KEY["solutions"].default
    return "" if solutions == heard else NEW_SOLUTIONS.format(guide=text(solutions_guide(solutions)))


def remember(session: str, solutions: str) -> bool:
    """Whether the choice the session heard was saved: a choice that can't be saved would be injected on every message."""
    try:
        heard_file(session).parent.mkdir(parents=True, exist_ok=True)
        heard_file(session).write_text(solutions, encoding="utf-8")
    except OSError:
        return False
    return True


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        payload = json.load(sys.stdin)
        event, session = payload.get("hook_event_name", ""), str(payload.get("session_id") or "")
        folder = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    is_cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    if event == "SubagentStart":
        guides = rules(folder, is_cloud)
    elif event == "SessionStart":
        guides = rules(folder, is_cloud, is_main_session=True)
        remember(session, settings.chosen("solutions", folder))
    elif event == "UserPromptSubmit":
        guides = new_solutions(session, folder)
        if not guides or not remember(session, settings.chosen("solutions", folder)):
            return
    else:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
