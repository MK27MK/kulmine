#!/usr/bin/env python3
"""Hold back the pieces of kulmine the user disabled for the project and that no hook of kulmine starts: a skill, a subagent, or a
text the agent opens as a file (`hooks/switches.py`).

`PreToolUse` on `Skill`, `Agent`, `Read` and `Bash`: denies the call that starts the skill or the subagent, and the one that reads
a text of a disabled piece in kulmine's own folder. The same file in another checkout of kulmine is work on kulmine, and passes.
The session then knows that the piece is disabled, so `guides/inject_guides.py` tells it when the user enables the piece.
`UserPromptExpansion`: stops the slash command of a disabled piece, and tells the user where to enable it.

It has no switch of its own: without it, a disabled skill would go on working.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
import session_memory  # noqa: E402
import settings  # noqa: E402
import shell  # noqa: E402
import switches  # noqa: E402

PREFIX = "kulmine:"
DENY = "kulmine: OFF001 The user disabled {name} for this project. Do the work without it, and leave its file unread."
STOP = "kulmine: {command} is disabled in {project}. Enable it on the Architecture screen: `kulmine open architecture --open`."
READERS = shell.READERS | {"awk", "sed"}


def is_off(key: str, folder: Path) -> bool:
    return bool(key) and not switches.is_on(key, folder)


def owner_of_command(command: str) -> str:
    """The key of the piece behind a slash command or a skill of kulmine, such as `kulmine:pages`."""
    name = command.removeprefix(PREFIX)
    files = (f"skills/{name}/SKILL.md", f"commands/{name}.md") if command.startswith(PREFIX) else ()
    return next(filter(None, map(switches.owner_of, files)), "")


def read_files(tool_name: str, tool_input: dict, folder: Path) -> Iterator[Path]:
    """The files a call reads."""
    if tool_name == "Read":
        yield folder / str(tool_input.get("file_path") or "")
    elif tool_name == "Bash":
        for step in shell.steps_from(str(tool_input.get("command") or ""), str(folder)):
            if step.program in READERS and not shell.is_in_place(step.program, step.arguments):
                yield from (Path(shell.placed(name, step.folder)) for name in (*step.arguments, *step.inputs)
                            if name.endswith(".md"))


def disabled_piece(tool_name: str, tool_input: dict, folder: Path) -> tuple[str, str]:
    """The key of the disabled piece the call would use, and its name for the agent; both "" for a call that uses none."""
    if tool_name == "Skill":
        skill = str(tool_input.get("skill") or "").removeprefix("/")
        key = owner_of_command(skill)
        return (key, f"the skill `{skill}`") if is_off(key, folder) else ("", "")
    if tool_name in ("Agent", "Task"):
        subagent = str(tool_input.get("subagent_type") or "")
        key = switches.owner_of(f"agents/{subagent.removeprefix(PREFIX)}.md") if subagent.startswith(PREFIX) else ""
        return (key, f"the subagent `{subagent}`") if is_off(key, folder) else ("", "")
    for file in read_files(tool_name, tool_input, folder):
        path = file.resolve()
        if path.suffix == ".md" and path.is_relative_to(switches.PLUGIN):
            name = path.relative_to(switches.PLUGIN).as_posix()
            if is_off(switches.owner_of(name), folder):
                return switches.owner_of(name), f"`{name}`"
    return "", ""


def main() -> None:
    try:
        event = json.load(sys.stdin)
        event_name, folder = event.get("hook_event_name"), Path(event.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    if event_name == "UserPromptExpansion":
        command = str(event.get("command_name") or "")
        if is_off(owner_of_command(command), folder):
            print(json.dumps({"decision": "block", "reason": STOP.format(command=f"/{command}", project=settings.project_name(folder))}))
        return
    key, name = disabled_piece(str(event.get("tool_name") or ""), event.get("tool_input") or {}, folder)
    if key:
        session = str(event.get("session_id") or "")
        # A call of a subagent carries the id of the main session, which hears nothing of the refusal.
        if session and not event.get("agent_id"):
            session_memory.remember_disabled_pieces(session, (session_memory.known_disabled_pieces(session) or set()) | {key})
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": DENY.format(name=name)}}))


if __name__ == "__main__":
    main()
