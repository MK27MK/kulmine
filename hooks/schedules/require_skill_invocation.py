#!/usr/bin/env python3
"""Deny a scheduled task whose prompt is anything but the invocation of a skill.

`PreToolUse` on the calls that write the prompt of a scheduled task: `create_scheduled_task` and `update_scheduled_task` of
the Claude desktop app, and `RemoteTrigger`, which writes the tasks that run in the cloud. A prompt passes when it is one line
that starts with a skill's name (`/shop:tidy ~/code/shop`). An update that leaves the prompt alone passes too.

Code can't tell an argument from an instruction added on the same line, so the rules in `rules.md`, the reason the agent
reads, draw that line.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

RULES = Path(__file__).resolve().parent / "rules.md"
INVOCATION = re.compile(r"/[a-z0-9][\w-]*(?::[\w-]+)?(?:[ \t]+\S[^\n]*)?", re.I)


def is_invocation(prompt: str) -> bool:
    return bool(INVOCATION.fullmatch(prompt.strip()))


def user_messages(body: object) -> Iterator[str]:
    """The texts of the user's messages anywhere in the body of a cloud task, or in a part of it."""
    if isinstance(body, dict):
        if body.get("role") == "user" and isinstance(body.get("content"), str):
            yield body["content"]
        for part in body.values():
            yield from user_messages(part)
    elif isinstance(body, list):
        for part in body:
            yield from user_messages(part)


def written_prompts(tool_name: str, tool_input: dict) -> list[str]:
    if tool_name == "RemoteTrigger":
        return list(user_messages(tool_input.get("body"))) if tool_input.get("action") in ("create", "update") else []
    prompt = tool_input.get("prompt")
    return [prompt] if isinstance(prompt, str) else []


def deny_reason() -> str:
    bullets = [line[2:] for line in RULES.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    return "kulmine: " + " ".join(bullets)


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict):
        return
    prompts = written_prompts(str(event.get("tool_name")), event.get("tool_input") or {})
    if not all(is_invocation(prompt) for prompt in prompts):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": deny_reason()}}))


if __name__ == "__main__":
    main()
