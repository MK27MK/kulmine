"""Ask a model judge for a verdict from a hook's code, with `claude -p`.

A prompt hook keeps no state between calls, so it judges every attempt from scratch. The hooks that need memory
(`hooks/stop/end_turn.py`, `hooks/judge/judge_text.py`, `hooks/verify/require_verification.py`) call the judge from code
instead and keep their own state.
The child `claude` runs with every hook off (`disableAllHooks`, and `KULMINE_HOOKS=off` for `hooks/run_hook.py`), no
MCP server and no tool. A judge that fails (no `claude`, a timeout, an error, an unreadable answer) returns None: the
caller lets a text pass and has a code change verified. The judge stays off in cloud sessions (`CLAUDE_CODE_REMOTE`),
like the prompt judges. `KULMINE_JUDGE_COMMAND` replaces `claude` (tests use it); `KULMINE_JUDGE_MODEL` picks the model.

While every call fails, every text passes unchecked. After `MIN_FAILED_CALLS` in a row `checks_off_notice` tells the user
the cause, once a day. `$CLAUDE_PLUGIN_DATA/judge/failed-calls` keeps the causes until the next verdict, and the empty file
`told` beside it the time of the last notice.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

JUDGE_TIMEOUT_SECONDS = 90
# Without a network `claude` retries for three minutes by default, longer than any caller waits. With five retries it gives
# up after 20 seconds and names the cause.
MAX_RETRIES = 5
VERDICT_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"},
                                                   "fault": {"type": "string"}}, "required": ["ok"]}
CHECKS_OFF_NOTICE = "kulmine's model checks are off: {cause}"
MIN_FAILED_CALLS = 2
DAY_SECONDS = 24 * 60 * 60
MAX_CAUSE_CHARS = 200
MISSING = "the `claude` command is missing. Install it to turn them on: https://code.claude.com/docs/en/setup"
TOO_SLOW = "the model took too long to answer."
UNREADABLE = "the `claude` command gave no readable answer."
SIGNED_OUT = "the `claude` command is signed out. Run `claude auth login` in a terminal to turn them on again."
NO_MODEL = "your account can't use their model. Name another one in the environment variable `KULMINE_JUDGE_MODEL`."
# `claude` words its errors for the user, with the step to take, so the notice repeats them. Only the errors with these
# openings name a step that fails outside a session (`/login`, `--model`) or no step at all.
CAUSE_BY_OPENING = {"Not logged in": SIGNED_OUT, "Failed to authenticate": SIGNED_OUT,
                    "There's an issue with the selected model": NO_MODEL}


def judge_file(name: str) -> Path:
    return Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "judge" / name


def failure_causes() -> list[str]:
    """The causes of the calls that failed since the last verdict, at most the last `MIN_FAILED_CALLS`."""
    try:
        return judge_file("failed-calls").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def record_call(cause: str | None) -> None:
    """Remember the cause of a failed call, or forget the earlier failures after a verdict (`cause` is None)."""
    failed_calls_file = judge_file("failed-calls")
    try:
        if cause:
            failed_calls_file.parent.mkdir(parents=True, exist_ok=True)
            failed_calls_file.write_text("\n".join([*failure_causes(), cause][-MIN_FAILED_CALLS:]), encoding="utf-8")
        else:
            failed_calls_file.unlink()
    except OSError:
        pass


def checks_off_notice() -> str | None:
    """The line for the user while every call fails, when the last failure came a day or more after the last notice."""
    causes, told_file = failure_causes(), judge_file("told")
    try:
        told_at = told_file.stat().st_mtime if told_file.exists() else 0
        if len(causes) < MIN_FAILED_CALLS or judge_file("failed-calls").stat().st_mtime - told_at < DAY_SECONDS:
            return None
        told_file.touch()
    except OSError:
        return None
    return CHECKS_OFF_NOTICE.format(cause=causes[-1])


def judge_command(schema: dict) -> list[str] | None:
    custom_command = os.environ.get("KULMINE_JUDGE_COMMAND")
    if custom_command:
        return [custom_command]
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return None
    return [shutil.which("claude") or "claude", "-p", "--model", os.environ.get("KULMINE_JUDGE_MODEL", "haiku"),
            "--settings", json.dumps({"disableAllHooks": True}), "--strict-mcp-config",
            "--mcp-config", json.dumps({"mcpServers": {}}), "--no-session-persistence", "--tools", "",
            "--output-format", "json", "--json-schema", json.dumps(schema)]


def printed_answer(stdout: str) -> dict:
    """The object that `claude -p --output-format json` prints, or an empty one when it printed none."""
    try:
        answer = json.loads(stdout)
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def parsed_verdict(answer: dict) -> dict | None:
    """The judge's verdict object from the answer of `claude`."""
    if answer.get("is_error"):
        return None
    verdict = answer.get("structured_output")
    if not isinstance(verdict, dict):
        try:
            verdict = json.loads(str(answer.get("result", "")).strip().removeprefix("```json").strip("`\n "))
        except ValueError:
            return None
    return verdict if isinstance(verdict, dict) and isinstance(verdict.get("ok"), bool) else None


def failure_cause(completed: subprocess.CompletedProcess) -> str:
    """The cause of a call without a verdict, in the words of `claude` unless `CAUSE_BY_OPENING` has better ones."""
    if completed.returncode == 0:
        return UNREADABLE
    words = str(printed_answer(completed.stdout).get("result") or completed.stderr)
    words = textwrap.shorten(words, MAX_CAUSE_CHARS, placeholder="…").removeprefix("API Error: ")
    known_causes = [cause for opening, cause in CAUSE_BY_OPENING.items() if words.startswith(opening)]
    return next(iter(known_causes), words or UNREADABLE)


def ask_judge(prompt: str, schema: dict = VERDICT_SCHEMA,
              timeout_seconds: float = JUDGE_TIMEOUT_SECONDS) -> dict | None:
    """The judge's verdict on `prompt`, with at least a boolean `ok`, or None when no verdict came back."""
    command = judge_command(schema)
    if not command:
        return None
    verdict = None
    try:
        completed = subprocess.run(command, input=prompt, capture_output=True, text=True,
                                   timeout=timeout_seconds, cwd=tempfile.gettempdir(),
                                   env={**os.environ, "KULMINE_HOOKS": "off", "CLAUDE_CODE_MAX_RETRIES": str(MAX_RETRIES)})
        verdict = parsed_verdict(printed_answer(completed.stdout)) if completed.returncode == 0 else None
        cause = None if verdict else failure_cause(completed)
    except subprocess.TimeoutExpired:
        cause = TOO_SLOW
    except OSError:
        cause = MISSING
    record_call(cause)
    return verdict
