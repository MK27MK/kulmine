#!/usr/bin/env python3
"""Decide whether the agent's turn may end: kulmine's only `Stop` hook.

Claude Code runs every `Stop` hook on each attempt to end a turn and keeps no memory between attempts. Separate hooks
each blocked on their own, and a prompt hook judged every rewrite from scratch, so each attempt met a new fault
until Claude Code's own cap on consecutive blocks ended the turn. This hook runs every check of the turn's end
itself and keeps state per turn, in `$CLAUDE_PLUGIN_DATA/stop/<session>.json`:

1. **Verifier.** `verify/require_verification.py` first: while it asks for `kulmine:verifier`, the final message is
   not written yet, so nothing else is checked. Its notice of a skipped verifier reaches the user when the turn ends,
   and so does the news that it ran out of time (`VERIFY_TIMEOUT_NOTICE`).
2. **Commit.** `git/require_commit.py`, whose first request of the turn passes the limits below, since the verifier may
   have used them up. The time of its last request is the only state kept from turn to turn.
3. **Message checks.** `chat/check_final_message.py`, `sources/require_user_sources.py` and the judge, whose findings
   go back together in one block, so the agent fixes them in one rewrite.
4. **Judge.** A model judges the first final message of the turn against the chat and writing rules
   (`STOP_JUDGE` in `judge/judges.py`), called with `claude -p` by `judge/call_judge.py`. On each rewrite it checks only whether its
   first findings are fixed and raises nothing new, so the open findings can only shrink. A judge that fails (no
   `claude`, a timeout, an error, an unreadable answer) lets the message pass, and so does a project that turned the
   reply checks off (`reply_checks` in `settings.py`). `checks_off_notice` tells the user when every call fails.
5. **Limits.** The message is sent back at most `MAX_MESSAGE_BLOCKS` times and the turn is blocked at most
   `MAX_BLOCKS` times. Claude Code's own cap of 8 resets at every tool call, so it never ends a loop that runs tools
   between attempts; these limits count every attempt of the turn. Past a limit the turn ends, the user sees the
   problems left as a `systemMessage`, and each is logged in `~/.kulmine/stop-unresolved.jsonl` (`UNRESOLVED_LOG`).
   Past the limits the judge only rechecks its open findings, so a fixed rewrite ends the turn clean.

A check that blocks answers with two texts: `reason` asks the agent for the fix, and `fault` names the problem to the
user in a few words, for the notice of the problems left.

A turn is the work after one message the user typed, or after one report of another session or of the app (`turn_id` in
`hooks/transcript.py`; `stop_hook_active` without a readable transcript).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS / "judge"))
from call_judge import ask_judge, checks_off_notice  # noqa: E402
from hook_rules import source_text  # noqa: E402
from judges import STOP_JUDGE, judge_prompt  # noqa: E402
from settings import is_on  # noqa: E402
from transcript import read_turn, shortened, turn_id  # noqa: E402

VERIFY_SCRIPT = "verify/require_verification.py"
COMMIT_SCRIPT = "git/require_commit.py"
FINAL_MESSAGE_SCRIPT = "chat/check_final_message.py"
MESSAGE_SCRIPTS = [FINAL_MESSAGE_SCRIPT, "sources/require_user_sources.py"]
# Every script this hook runs, for the web app's map of kulmine (`app/architecture.py`).
CHECK_SCRIPTS = [VERIFY_SCRIPT, COMMIT_SCRIPT, *MESSAGE_SCRIPTS]
# One rewrite only: Claude Code shows every attempt, so each block leaves another version of the message on screen.
MAX_MESSAGE_BLOCKS = 1
MAX_BLOCKS = 6
# `hooks.json` gives this hook 280 s. Its longest run takes 265: 75 for the verifier's script and 60 for the check of the
# final message, 45 and 40 of them for their own question to a model, 20 for each of the other two scripts and 90 for the
# judge of the message.
SCRIPT_TIMEOUT_SECONDS = 20
TIMEOUT_SECONDS_BY_SCRIPT = {VERIFY_SCRIPT: 75, FINAL_MESSAGE_SCRIPT: 60}
VERIFY_TIMEOUT_NOTICE = ("kulmine ran out of time before it could tell whether this turn needs the verifier, so the "
                         "turn went unverified.")
UNRESOLVED_LOG = Path.home() / ".kulmine" / "stop-unresolved.jsonl"

RECHECK_FRAME = """You are kulmine's judge. Earlier in this turn you judged the chat message the agent ends its turn with, against the rules below, and asked for a rewrite with these findings:

<findings>
{findings}
</findings>

<rules>
{rules}
</rules>

The rewritten message and the user's request, as JSON: $ARGUMENTS

Check only whether each finding above still holds for the rewritten message. Raise nothing else: a fault the findings do not name is out of scope, even a real one. Return {{"ok": true}} when every finding is fixed. Otherwise return {{"ok": false, "reason": "kulmine: rewrite your last chat message: ...", "fault": "the reply ..."}}. The reason names only the findings still present, each with its quoted words and the rewrite that fixes it, without a mention of this check. The fault tells the user the remaining problem, in English and at most fifteen words, as in "the reply leaves out that the old prices are still on the site"."""

MERGED_REASON = "kulmine: fix all of these in one rewrite ({n_of_attempt} of {max_attempts}):\n\n{problems}"
UNRESOLVED_MESSAGE = ("kulmine let the turn end with these problems open, logged in ~/.kulmine/stop-unresolved.jsonl:\n"
                      "{problems}")


def data_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "stop"


def state_path(session: str) -> Path:
    return data_dir() / (re.sub(r"[^\w-]", "_", session) + ".json")


def load_state(session: str) -> dict:
    try:
        return json.loads(state_path(session).read_text())
    except (OSError, ValueError):
        return {}


def save_state(session: str, state: dict) -> bool:
    """Whether `state` was saved: a hook that cannot count its blocks never blocks."""
    path = state_path(session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state))
    except OSError:
        return False
    return True


def new_turn() -> dict:
    return {"n_of_blocks": 0, "is_commit_asked": False, "n_of_message_blocks": 0, "is_judged": False,
            "judge_request": None, "verify_notice": None, "told_notice": None}


def script_answer(script: str, event_text: str, timeout_seconds: float | None = None) -> dict:
    """The JSON a check script prints, or {} when it prints none or fails."""
    timeout_seconds = timeout_seconds or TIMEOUT_SECONDS_BY_SCRIPT.get(script, SCRIPT_TIMEOUT_SECONDS)
    try:
        completed = subprocess.run([sys.executable, str(HOOKS / "run_hook.py"), script], input=event_text,
                                   capture_output=True, text=True, timeout=timeout_seconds)
        answer = json.loads(completed.stdout) if completed.returncode == 0 else None
    except subprocess.TimeoutExpired:
        return {"systemMessage": VERIFY_TIMEOUT_NOTICE} if script == VERIFY_SCRIPT else {}
    except (OSError, ValueError):
        return {}
    return answer if isinstance(answer, dict) else {}


def block_reason(answer: dict) -> str | None:
    """The reason a script's answer gives to keep the turn going, or None when it lets the turn end."""
    return str(answer["reason"]) if answer.get("decision") == "block" and answer.get("reason") else None


def fault(answer: dict) -> str:
    """The problem a check found, in its words for the user, or the start of its request to the agent when it gave none."""
    return shortened(str(answer.get("fault") or str(answer["reason"]).splitlines()[0]))


def judge_answer(message: str, user_words: str, state: dict) -> dict | None:
    """The judge's request for a rewrite, in the form of a check script's answer, or None. `state` keeps it for the
    recheck of the rewrite."""
    if not message.strip():
        return None
    arguments = json.dumps({"last_assistant_message": message, "user_request": user_words}, ensure_ascii=False)
    if not state["is_judged"]:
        state["is_judged"] = True
        prompt = judge_prompt(STOP_JUDGE)
    elif state["judge_request"]:
        rules = "\n\n".join(source_text(source) for source in STOP_JUDGE["sources"])
        prompt = RECHECK_FRAME.format(findings=state["judge_request"]["reason"], rules=rules)
    else:
        return None
    verdict = ask_judge(prompt.replace("$ARGUMENTS", arguments))
    state["judge_request"] = None
    if verdict and not verdict["ok"] and verdict.get("reason"):
        state["judge_request"] = {"decision": "block", "reason": str(verdict["reason"]), "fault": verdict.get("fault")}
    return state["judge_request"]


def log_unresolved(event: dict, problems: list[str]) -> None:
    """Append the problems to `UNRESOLVED_LOG`; a log that cannot be written loses the line, never the turn's end."""
    try:
        UNRESOLVED_LOG.parent.mkdir(parents=True, exist_ok=True)
        with UNRESOLVED_LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"at": time.time(), "session_id": event.get("session_id"),
                                  "transcript_path": event.get("transcript_path"), "problems": problems},
                                 ensure_ascii=False) + "\n")
    except OSError:
        pass


def decision(event: dict, state: dict) -> dict | None:
    """The hook's output for this attempt to end the turn. Updates `state`."""
    event_text = json.dumps(event, ensure_ascii=False)
    has_blocks_left = state["n_of_blocks"] < MAX_BLOCKS
    verify_answer = script_answer(VERIFY_SCRIPT, event_text)
    if verify_answer:
        state["verify_notice"] = verify_answer.get("systemMessage")
    verify_reason = block_reason(verify_answer)
    if verify_reason and has_blocks_left:
        state["n_of_blocks"] += 1
        return {"decision": "block", "reason": verify_reason}
    if has_blocks_left or not state["is_commit_asked"]:
        commit_event = json.dumps({**event, "commit_asked_at": state["commit_asked_at"]})
        commit_reason = block_reason(script_answer(COMMIT_SCRIPT, commit_event))
        if commit_reason:
            state["n_of_blocks"] += 1
            state.update(is_commit_asked=True, commit_asked_at=time.time())
            return {"decision": "block", "reason": commit_reason}
    message = event.get("last_assistant_message")
    turn = read_turn(event.get("transcript_path"))
    if not isinstance(message, str):
        message = turn.final_text
    problems = [answer for answer in (script_answer(script, event_text) for script in MESSAGE_SCRIPTS)
                if block_reason(answer)]
    can_block = has_blocks_left and state["n_of_message_blocks"] < MAX_MESSAGE_BLOCKS
    if not is_on(STOP_JUDGE["setting"], event.get("cwd")):
        judge_problem = None
    # Past the limits the judge rechecks its open findings once more, so a fixed rewrite ends the turn clean.
    elif can_block or (state["judge_request"] and not state.get("is_rechecked_past_limits")):
        state["is_rechecked_past_limits"] = not can_block
        judge_problem = judge_answer(message, turn.words, state)
    else:
        judge_problem = state["judge_request"]
    if judge_problem:
        problems.append(judge_problem)
    if problems and can_block:
        state["n_of_blocks"] += 1
        state["n_of_message_blocks"] += 1
        if len(problems) == 1:
            return {"decision": "block", "reason": block_reason(problems[0])}
        listed = "\n\n".join(f"{n_of_problem}. {block_reason(problem)}" for n_of_problem, problem in enumerate(problems, 1))
        return {"decision": "block", "reason": MERGED_REASON.format(
            n_of_attempt=state["n_of_message_blocks"], max_attempts=MAX_MESSAGE_BLOCKS, problems=listed)}
    # The verifier's script may give its notice at an attempt the message checks sent back, or repeat it: the user reads
    # it once, as the turn ends.
    notices = [None if state["verify_notice"] == state["told_notice"] else state["verify_notice"], checks_off_notice()]
    state["told_notice"] = state["verify_notice"]
    unresolved = ([verify_answer] if verify_reason else []) + problems
    if unresolved:
        log_unresolved(event, [block_reason(problem) for problem in unresolved])
        listed = "\n".join(f"- {fault(problem)}" for problem in unresolved)
        notices.append(UNRESOLVED_MESSAGE.format(problems=listed))
    return {"systemMessage": "\n".join(filter(None, notices))} if any(notices) else None


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or not event.get("session_id"):
        return
    session = event["session_id"]
    state = load_state(session)
    key = turn_id(event.get("transcript_path"))
    is_same_turn = state.get("turn") == key if key else bool(event.get("stop_hook_active"))
    state = {**new_turn(), "commit_asked_at": state.get("commit_asked_at", 0), **(state if is_same_turn else {}),
             "turn": key}
    hook_output = decision(event, state)
    if save_state(session, state) and hook_output:
        print(json.dumps(hook_output, ensure_ascii=False))


if __name__ == "__main__":
    main()
