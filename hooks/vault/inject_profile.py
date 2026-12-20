#!/usr/bin/env python3
"""Hand every session and subagent the agent's profile of the user: their writing style and the edge of their
knowledge in each field, as the agent keeps it in its own branch of the vault.

`SessionStart` and `SubagentStart`: finds the notes of the agent's branch (`ai`, committed) whose frontmatter holds
`kulmine: profile` and puts their text in the context, with the instruction to write and explain from it. The agent
chooses the note's name and folder; the field is how this hook finds it. With no vault, no AI copy or no such note it
says only where to start one, so the agent builds the profile the first time a session shows something about the
user. Silent with no vault connected or with `KULMINE_STYLE=off`.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import vault  # noqa: E402

FIELD = "kulmine: profile"
# The hook cuts a profile that grows past this many characters: it enters every session, and a long one costs every turn.
MAX_CHARACTERS = 6000
CONTEXT = ("Your profile of the user, from your branch of their vault ({paths}): how they write and how far their "
           "knowledge goes in each field. Write chat and pages in their style, start each explanation at the edge it "
           "records, and update the note in your branch when a session shows it is wrong or out of date.\n\n{text}")
MISSING = ("You keep no profile of the user yet. When a session shows how the user writes or how far their knowledge "
           "goes in a field, start one in your branch of their vault (`kulmine vault ai path` prints its folder): any "
           f"note whose frontmatter holds `{FIELD}`, which every later session receives at its start.")


def profile_notes(connected_vault: Path) -> list[str]:
    """The notes of the agent's branch whose frontmatter marks them as its profile of the user, by path."""
    if not ai_copy.is_repository(connected_vault) or not ai_copy.ai_branches(connected_vault):
        return []
    listing = ai_copy.git(connected_vault, "grep", "-l", "-F", "-e", FIELD, ai_copy.AI_BRANCH, "--", "*.md",
                          check=False) or ""
    paths = [line.split(":", 1)[1] for line in listing.splitlines() if ":" in line]
    return [path for path in paths if FIELD in (vault.FRONTMATTER.match(note_text(connected_vault, path)) or [""])[0]]


def note_text(connected_vault: Path, path: str) -> str:
    return ai_copy.git(connected_vault, "show", f"{ai_copy.AI_BRANCH}:{path}", check=False) or ""


def context(connected_vault: Path) -> str:
    # A vault outside git has no branch for the agent yet: `kulmine vault ai path` says to run `git init` when needed.
    if not ai_copy.is_repository(connected_vault):
        return ""
    paths = profile_notes(connected_vault)
    if not paths:
        return MISSING
    body = "\n\n".join(vault.FRONTMATTER.sub("", note_text(connected_vault, path)).strip() for path in paths)
    if len(body) > MAX_CHARACTERS:
        body = body[:MAX_CHARACTERS] + "\n\n[cut: the profile runs past its budget; shorten it in your branch]"
    return CONTEXT.format(paths=", ".join(paths), text=body)


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        event = json.load(sys.stdin).get("hook_event_name", "")
    except (OSError, ValueError, AttributeError):
        return
    connected_vault = vault.connected()
    if event not in ("SessionStart", "SubagentStart") or connected_vault is None:
        return
    try:
        profile = context(connected_vault.resolve())
    except (OSError, ai_copy.Invalid):
        return
    if not profile:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": profile}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
