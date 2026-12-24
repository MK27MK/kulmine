#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the rules no hook can check, the chat rules and the ones on commits.

A rule a hook can check lives in that hook's `rules.md`. The guides are the files in `rules/`, which govern the agent's
work and decisions, and the one in `rules/solutions/` for the kind of solution the project chose (`solutions` in
`hooks/settings.py`). A guide that only serves a part the project turned off stays out (`guides` in the same file).

- `SessionStart` injects them into the main session, at start and again after a compaction, together with the chat
  rules (`CHAT`): the Stop hook's model check reads every final reply against them, and an agent that writes the reply
  without having read them gets it sent back on most turns. The rules on commits (`COMMITS`) come along for the same
  reason, in a git repository whose project keeps them on.
- `SubagentStart` injects the guides into every subagent, which has a system prompt of its own and writes no chat
  reply to the user.
- `UserPromptSubmit` brings the user's switch of a setting (`SWITCHED_KEYS`) to an open session, which holds the guide of
  the earlier choice. The choice a session last heard is in `<setting>/<session>` in the plugin's data folder.

In a cloud session (`CLAUDE_CODE_REMOTE`), where the model checks do not run, the first two also inject the rules those
checks hold (`JUDGED`), so the agent meets them up front instead.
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
VAULT = RULES / "vault.md"
CHAT = ROOT / "hooks" / "chat" / "rules.md"
COMMITS = ROOT / "hooks" / "git" / "rules.md"
JUDGED = [CHAT, ROOT / "hooks" / "writing" / "rules.md"]
# The settings whose switch reaches an open session with the user's next message.
SWITCHED_KEYS = ("solutions", "commits", "kb_notes")
NEW_SOLUTIONS = ("The user changed the kind of solution this project wants. From this message on, the rules below replace "
                 "the ones on solutions you received before.\n\n{guide}")
TURNED_ON = "The user turned {part} on for this project. From this message on, follow the rules below.\n\n{guide}"
COMMITS_OFF = "The user turned commits off for this project. From this message on, commit only when the user asks."


def text(guide: Path) -> str:
    return guide.read_text(encoding="utf-8").strip()


def solutions_guide(solutions: str) -> Path:
    return RULES / "solutions" / f"{solutions}.md"


def rules(folder: Path, is_cloud: bool = False, is_main_session: bool = False) -> str:
    """Every guide for the project around `folder`; in the main session the rules on commits and the chat rules too, and
    in a cloud session every rule the model checks hold."""
    guides = [guide for guide in sorted(RULES.glob("*.md"))
              if not settings.is_file_off(f"rules/{guide.name}", folder)]
    guides.append(solutions_guide(settings.chosen("solutions", folder)))
    if is_main_session and settings.is_on("commits", folder) and checkout(str(folder)):
        guides.append(COMMITS)
    return "\n\n".join(text(guide) for guide in guides + (JUDGED if is_cloud else [CHAT] if is_main_session else []))


def new_guide(key: str, option: str, folder: Path) -> str:
    """The words that bring the user's new choice for the setting `key` to an open session, or "" when it needs none."""
    if key == "solutions":
        return NEW_SOLUTIONS.format(guide=text(solutions_guide(option)))
    if key == "kb_notes":
        # Turned off, the notes stop reaching the session, and their guide has nothing left to act on.
        return TURNED_ON.format(part="their notes", guide=text(VAULT)) if option == settings.ON else ""
    if not checkout(str(folder)):
        return ""
    return TURNED_ON.format(part="commits", guide=text(COMMITS)) if option == settings.ON else COMMITS_OFF


def heard_file(session: str, key: str) -> Path:
    """The file with the choice for the setting `key` the session last heard."""
    data_folder = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data_folder / key / re.sub(r"[^\w-]", "_", session)


def heard(session: str, key: str) -> str:
    try:
        return heard_file(session, key).read_text(encoding="utf-8")
    except OSError:
        return settings.SETTING_BY_KEY[key].default


def remember(session: str, key: str, option: str) -> bool:
    """Whether the choice the session heard was saved: a choice that can't be saved would be injected on every message."""
    try:
        heard_file(session, key).parent.mkdir(parents=True, exist_ok=True)
        heard_file(session, key).write_text(option, encoding="utf-8")
    except OSError:
        return False
    return True


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        event, session = payload.get("hook_event_name", ""), str(payload.get("session_id") or "")
        folder = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    is_cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    option_by_key = {key: settings.chosen(key, folder) for key in SWITCHED_KEYS}
    if event == "SubagentStart":
        guides = rules(folder, is_cloud)
    elif event == "SessionStart":
        guides = rules(folder, is_cloud, is_main_session=True)
        for key, option in option_by_key.items():
            remember(session, key, option)
    elif event == "UserPromptSubmit":
        guides = "\n\n".join(filter(None, (new_guide(key, option, folder) for key, option in option_by_key.items()
                                           if option != heard(session, key) and remember(session, key, option))))
    else:
        return
    if not guides:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
