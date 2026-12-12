#!/usr/bin/env python3
"""Keep the kulmine style and rules in the agent's context for the whole session.

The style is the output style `output-styles/kulmine.md`, which the plugin forces on the main session and which stays
in the system prompt even after compaction. The rules are the files in `rules/`, which govern every text and every
line of code the agent writes, chat or not. This script carries both where the output style does not reach, chosen by
`hook_event_name`:

- `SessionStart`: injects the rules into the main session, at start and again after a compaction.
- `SubagentStart`: injects the whole style and the rules into every subagent, which has a system prompt of its own.
- `UserPromptSubmit`: on every user message injects the core rule, the style's first paragraph, so the rules stay close
  to the reply they govern and the core rule cannot drift from the text.

`SessionStart` and `SubagentStart` also say which Linear tools reach the project's own workspace, or that the user
must connect it with `kulmine linear` (`skills/tracking/scripts/linear.py`).

Both events also carry the project's three languages (`language` in `.kulmine/config.json`, read by `pages.py`), so
the agent writes issues, committed work and chat each in its own.

Silent with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT = ROOT / "output-styles" / "kulmine.md"
RULES = ROOT / "rules"
sys.path.insert(0, str(ROOT / "skills" / "pages" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "tracking" / "scripts"))
import linear  # noqa: E402
import pages  # noqa: E402
EVENTS = {"SessionStart", "SubagentStart", "UserPromptSubmit"}


def body(text: str) -> str:
    """The text without the output style's frontmatter."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def core_rule(text: str) -> str:
    """The first paragraph after the heading."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip() and not p.lstrip().startswith("#")]
    return paragraphs[0] if paragraphs else ""


def project(start: Path) -> Path:
    """The nearest folder, from `start` upwards, with `.kulmine/config.json`; `start` itself when there is none."""
    for folder in (start, *start.parents):
        if (folder / ".kulmine" / "config.json").is_file():
            return folder
    return start


def languages(cwd: Path) -> str:
    try:
        lang = pages.config(project(cwd))["language"]
    except (OSError, ValueError):
        lang = pages.LANGUAGES
    chat = "the language of the user's last message" if lang["chat"] == "adaptive" else f'`{lang["chat"]}`'
    return (f"Languages: chat, pages and Artifacts in {chat}; issue tracker (titles, descriptions, comments) in "
            f'`{lang["tracker"]}`; produced work (code, comments, docs, commits, PRs) in `{lang["work"]}`. '
            f'The chat keeps its language even right after you read docs, diffs or tool output in another one.')


def rules() -> str:
    """Every file in `rules/`, in name order."""
    return "\n\n".join(rule.read_text(encoding="utf-8").strip() for rule in sorted(RULES.glob("*.md")))


def context(event: str, text: str, cwd: Path) -> str:
    if event == "UserPromptSubmit":
        return "kulmine style active. " + core_rule(text) + "\n\n" + languages(cwd)
    tracker = linear.status(project(cwd))
    if event == "SessionStart":
        return "\n\n".join(filter(None, [rules(), tracker]))
    return "\n\n".join(filter(None, [text.strip(), rules(), languages(cwd), tracker]))


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "")
        cwd = Path(payload.get("cwd") or os.getcwd())
        text = body(TEXT.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return
    if event not in EVENTS:
        return
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": context(event, text, cwd)}}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
