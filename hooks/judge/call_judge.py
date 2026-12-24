"""Ask a model judge for a verdict from a hook's code, with `claude -p`.

A prompt hook keeps no state between calls, so it judges every attempt from scratch. The hooks that need memory
(`hooks/stop/end_turn.py`, `hooks/judge/judge_text.py`, `hooks/verify/require_verification.py`) call the judge from code
instead and keep their own state.
The child `claude` runs with every hook off (`disableAllHooks`, and `KULMINE_HOOKS=off` for `hooks/run_hook.py`), no
MCP server and no tool. A judge that fails (no `claude`, a timeout, an error, an unreadable answer) returns None: the
caller lets a text pass and has a code change verified. The judge stays off in cloud sessions (`CLAUDE_CODE_REMOTE`),
like the prompt judges. `KULMINE_JUDGE_COMMAND` replaces `claude` (tests use it); `KULMINE_JUDGE_MODEL` picks the model.

A signed-out `claude` fails every call, which turns the model checks off without a word: `signed_out_notice` tells the
user, once a day. Two empty files in `$CLAUDE_PLUGIN_DATA/judge-sign-in/` keep the times: `signed-out`, touched by each
such failure and gone after a verdict, and `told`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

JUDGE_TIMEOUT_SECONDS = 90
VERDICT_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"},
                                                   "fault": {"type": "string"}}, "required": ["ok"]}
# How `claude -p` words the failure when nobody is signed in or the sign-in ended. Only the text tells it apart: the
# status is null for an ended sign-in, and 401 for a wrong API key too, which a new sign-in leaves wrong.
SIGNED_OUT_OPENINGS = ("Not logged in", "Failed to authenticate")
SIGNED_OUT_NOTICE = ("kulmine's model checks are off: the `claude` command is signed out. Run `claude auth login` in a "
                     "terminal to turn them on again.")
DAY_SECONDS = 24 * 60 * 60


def sign_in_file(name: str) -> Path:
    return Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "judge-sign-in" / name


def record_sign_in(is_signed_out: bool) -> None:
    """Remember whether the call that just ended found `claude` signed out."""
    signed_out = sign_in_file("signed-out")
    try:
        if is_signed_out:
            signed_out.parent.mkdir(parents=True, exist_ok=True)
            signed_out.touch()
        else:
            signed_out.unlink()
    except OSError:
        pass


def signed_out_notice() -> str | None:
    """The line for the user when a call finds `claude` signed out a day or more after they were last told."""
    told = sign_in_file("told")
    try:
        told_at = told.stat().st_mtime if told.exists() else 0
        if sign_in_file("signed-out").stat().st_mtime - told_at < DAY_SECONDS:
            return None
        told.touch()
    except OSError:
        return None
    return SIGNED_OUT_NOTICE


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


def is_signed_out(stdout: str) -> bool:
    """Whether `claude -p --output-format json` failed for want of a sign-in."""
    try:
        envelope = json.loads(stdout)
    except ValueError:
        return False
    return (isinstance(envelope, dict) and bool(envelope.get("is_error"))
            and str(envelope.get("result", "")).startswith(SIGNED_OUT_OPENINGS))


def ask_judge(prompt: str, schema: dict = VERDICT_SCHEMA,
              timeout_seconds: float = JUDGE_TIMEOUT_SECONDS) -> dict | None:
    """The judge's verdict on `prompt`, with at least a boolean `ok`, or None when no verdict came back."""
    command = judge_command(schema)
    if not command:
        return None
    try:
        completed = subprocess.run(command, input=prompt, capture_output=True, text=True,
                                   timeout=timeout_seconds, cwd=tempfile.gettempdir(),
                                   env={**os.environ, "KULMINE_HOOKS": "off"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    verdict = parsed_verdict(completed.stdout) if completed.returncode == 0 else None
    if verdict or is_signed_out(completed.stdout):
        record_sign_in(is_signed_out=verdict is None)
    return verdict
