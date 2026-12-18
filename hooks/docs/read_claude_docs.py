#!/usr/bin/env python3
"""Block edits to Claude Code's configuration until this session has read Claude Code's documentation.

`PreToolUse` on `Edit|Write`: an edit to Claude Code's configuration is denied until `mark_claude_docs_read.py` has
marked the session as one that read the documentation. Configuration is recognized by its path after resolving
symlinks: `.md` and `.json` files under `.claude/`, `.json` files under `.claude-plugin/`, `hooks/hooks.json`,
`.mcp.json`, `CLAUDE.md`, `CLAUDE.local.md`, `SKILL.md`, and `.md` files in an `agents/` or `output-styles/` folder.
A `settings.json` or `plugin.json` elsewhere belongs to another tool. `PreToolUse` on `Bash`
denies a command that writes such a file (a redirect, `tee`, `sed -i`, `cp`, `mv`, as `hooks/shell.py` reads them).

Once the documentation has been read, every edit in the session passes: the check is that a page was read, not which
one.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shell  # noqa: E402

STATE = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "docs-read"
DOCS = "code.claude.com/docs"
# File names that belong to Claude Code: configuration wherever they are.
CONFIG_NAMES = {"SKILL.md", "CLAUDE.md", "CLAUDE.local.md", ".mcp.json"}
# Under `.claude/`, these hold work, memory or a list of dev servers, not configuration.
NOT_CONFIG = ("worktrees", "projects", "plans", "plugins", "launch.json")
DENY = (
    "{name} configures Claude Code, and this session has not read Claude Code's documentation. Remembered facts "
    "about Claude Code go stale, so first read the page that covers this file: fetch it from "
    "https://code.claude.com/docs/llms.txt with WebFetch or with `curl` in Bash, or ask the claude-code-guide agent. "
    "Check every field you will write against it, then retry the edit."
)


def is_config(file_path: str) -> bool:
    path = Path(os.path.realpath(file_path))
    if path.name in CONFIG_NAMES:
        return True
    parts = path.parts
    # Only what follows the last `.claude/worktrees/<name>/` belongs to the file being edited.
    for i in range(len(parts) - 2, -1, -1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            parts = parts[i + 3:]
            break
    if ".claude" in parts:
        rest = parts[parts.index(".claude") + 1:]
        return bool(rest) and rest[0] not in NOT_CONFIG and path.suffix in {".md", ".json"}
    if path.suffix == ".json" and ".claude-plugin" in parts[:-1]:
        return True
    if parts[-2:] == ("hooks", "hooks.json"):
        return True
    return path.suffix == ".md" and any(p in {"agents", "output-styles"} for p in parts[:-1])


def marker(session: str) -> Path:
    return STATE / re.sub(r"[^\w-]", "_", session)


def main() -> None:
    event = json.load(sys.stdin)
    if marker(event["session_id"]).exists():
        return
    tool_input = event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or os.getcwd())
    if event.get("tool_name") == "Bash":
        command = str(tool_input.get("command") or "")
        file_paths = [str(cwd / Path(name).expanduser()) for name in shell.written_paths(command, str(cwd))]
        for sources, destination in shell.copies(command):
            target = cwd / Path(destination).expanduser()
            file_paths += [str(target / Path(source).name) if target.is_dir() else str(target) for source in sources]
    else:
        file_paths = [str(tool_input.get("file_path", ""))]
    for file_path in file_paths:
        if file_path and is_config(file_path):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY.format(name=Path(file_path).name),
            }}))
            return


if __name__ == "__main__":
    main()
