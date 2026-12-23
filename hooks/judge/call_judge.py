"""Ask a model judge for a verdict from a hook's code, with `claude -p`.

A prompt hook keeps no state between calls, so it judges every attempt from scratch. The hooks that need memory
(`hooks/stop/end_turn.py`, `hooks/judge/judge_edits.py`) call the judge from code instead and keep their own state.
The child `claude` runs with every hook off (`disableAllHooks`, and `KULMINE_HOOKS=off` for `hooks/run_hook.py`), no
MCP server and no tool. A judge that fails (no `claude`, a timeout, an error, an unreadable answer) returns None, and
the caller lets the text pass. The judge stays off in cloud sessions (`CLAUDE_CODE_REMOTE`), like the prompt judges.
`KULMINE_JUDGE_COMMAND` replaces `claude` (tests use it); `KULMINE_JUDGE_MODEL` picks the model.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

JUDGE_TIMEOUT_SECONDS = 90
VERDICT_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"}},
                  "required": ["ok"]}


def judge_command(schema: dict) -> list[str] | None:
    custom = os.environ.get("KULMINE_JUDGE_COMMAND")
    if custom:
        return [custom]
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return None
    claude = shutil.which("claude")
    if not claude:
        return None
    return [claude, "-p", "--model", os.environ.get("KULMINE_JUDGE_MODEL", "haiku"),
            "--settings", json.dumps({"disableAllHooks": True}), "--strict-mcp-config",
            "--mcp-config", json.dumps({"mcpServers": {}}), "--no-session-persistence", "--tools", "",
            "--output-format", "json", "--json-schema", json.dumps(schema)]


def parsed_verdict(stdout: str) -> dict | None:
    """The judge's verdict object from the JSON that `claude -p --output-format json` prints."""
    try:
        envelope = json.loads(stdout)
    except ValueError:
        return None
    if not isinstance(envelope, dict) or envelope.get("is_error"):
        return None
    verdict = envelope.get("structured_output")
    if not isinstance(verdict, dict):
        try:
            verdict = json.loads(str(envelope.get("result", "")).strip().removeprefix("```json").strip("`\n "))
        except ValueError:
            return None
    return verdict if isinstance(verdict, dict) and isinstance(verdict.get("ok"), bool) else None


def ask_judge(prompt: str, schema: dict = VERDICT_SCHEMA) -> dict | None:
    """The judge's verdict on `prompt`, with at least a boolean `ok`, or None when no verdict came back."""
    command = judge_command(schema)
    if not command:
        return None
    try:
        completed = subprocess.run(command, input=prompt, capture_output=True, text=True,
                                   timeout=JUDGE_TIMEOUT_SECONDS, cwd=tempfile.gettempdir(),
                                   env={**os.environ, "KULMINE_HOOKS": "off"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parsed_verdict(completed.stdout) if completed.returncode == 0 else None
