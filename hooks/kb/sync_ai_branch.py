#!/usr/bin/env python3
"""Send the agent's commits in its branch of the KB to GitHub as soon as it makes them.

`PostToolUse` on `Bash`: after a command run in the AI copy or naming it, when the `ai` branch differs from the one
GitHub last showed, runs `ai_copy.sync`. The computer of a cloud session is discarded with the session, and a commit
that stayed there would be lost. On a failure it tells the agent, which runs `kulmine kb ai sync` again. Silent with
no KB connected, and on a computer whose KB's GitHub repository has no `ai` branch.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import kb  # noqa: E402

FAILED = ("Your commits in the AI copy of the KB have not reached GitHub: {error}\nOnce that is settled, run `kulmine "
          "kb ai sync`: a cloud session's computer is discarded with the session, and so are the commits left on it.")


def is_about_copy(command: str, cwd: Path, copy: Path) -> bool:
    return copy.name in command or "kb ai" in command or cwd.is_relative_to(copy)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if connected_kb is None:
        return
    kb_folder = connected_kb.resolve()
    command = str((payload.get("tool_input") or {}).get("command") or "")
    cwd = Path(payload.get("cwd") or os.getcwd()).resolve()
    if not is_about_copy(command, cwd, ai_copy.copy_path(kb_folder)) or not ai_copy.is_repository(kb_folder):
        return
    agent_commit = ai_copy.commit_id(kb_folder, ai_copy.AI_BRANCH)
    if not agent_commit or agent_commit == ai_copy.commit_id(kb_folder, ai_copy.REMOTE_AI):
        return
    try:
        ai_copy.sync(kb_folder)
    except ai_copy.Invalid as error:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": FAILED.format(error=error)}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
