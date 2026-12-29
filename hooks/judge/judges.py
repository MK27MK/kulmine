#!/usr/bin/env python3
"""The model judge of the rules only a model can check, and the prompt it gets.

Code checks the rules it can compute (`hooks/chat/check_final_message.py`, `hooks/writing/check_written_text.py`,
`hooks/writing/deny_published_em_dash.py`, `hooks/context/deny_approval_writes.py`). A model judges one text,
the chat message that ends the turn, against the rules on replies, on disagreement and on writing (`STOP_JUDGE`,
`hooks/stop/end_turn.py`).

No judge is a prompt hook: a prompt hook keeps no state, so it judges every rewrite from scratch and can raise a new
fault each time without end. The hook calls the judge from code (`call_judge.py`), keeps its findings per turn and
caps the blocks. The prompt reads the rules files when it is built, so a change to them takes effect at once.

A judge names its rules in `sources` (`hooks/hook_rules.py`), and in `left_out` the ids of the rules other checks cover.
`hook` is the script calling the judge, and `setting` the setting that turns the judge off without that script. The web app's
list of rules reads them (`app/architecture.py`).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "hooks"), str(ROOT / "hooks" / "chat")]
from check_final_message import MAX_ANSWER_CHARS, MAX_PAGE_CHARS, MAX_REPORT_CHARS  # noqa: E402
from hook_rules import REPLIES, WRITING, source_text  # noqa: E402

DISAGREEMENT = "rules/judgment.md#Disagreement"

FRAME = """You are kulmine's judge. kulmine promises its user that {surface} follows the rules below. Judge only {target}, and only against these rules.

<rules>
{rules}
</rules>

The hook input, as JSON: $ARGUMENTS

{scope}{leave_out}
Flag only a violation you can quote word for word and tie to one rule, and propose only rewrites that keep every fact of the text true: a rule never turns a true negative statement into a false positive one. A rule that, by its own words, does not apply to this kind of text is not broken. Return {{"ok": true}} when no rule is broken. Otherwise return {{"ok": false, "reason": "kulmine: {fix}"}}, with the reason listing each violation as the quoted words, the id and the words of the rule they break and the rewrite that follows it, and asking for the rewrite without a mention of this check."""

LEAVE_OUT = " Other checks cover these rules, so leave them out: {ids}."

# The judge of the chat message that ends a turn. `hooks/stop/end_turn.py` calls it from code, once per turn, because
# a prompt hook keeps no state between the attempts of a turn and so finds new faults in every rewrite.
STOP_JUDGE = {
    "surface": "every chat message the agent ends a turn with",
    "target": "`last_assistant_message`, the chat message the user reads, in the light of `user_request`, the words the "
              "user typed this turn",
    "hook": "hooks/stop/end_turn.py",
    "setting": "reply_checks",
    "sources": [REPLIES, DISAGREEMENT, WRITING],
    "left_out": ["CHAT004", "CHAT008", "CHAT010", "CHAT012", "CHAT013", "TEXT014"],
    "scope": ("Code already checks the words of the `>` quotes: leave those out. The message is written in the user's language; "
              "judge it in that language. "
              "Never ask to cut the subject of the user's request: a message about hooks answers a request about hooks. "
              "An empty `user_request` means the message reports on work that ended while the user typed nothing. "
              f"Every rewrite you propose passes those code checks: a report of finished work is at most "
              f"{MAX_REPORT_CHARS} characters of prose, with the user's steps as a short list when there are several, a message with a page link is the link and one sentence of "
              f"at most {MAX_PAGE_CHARS}, any other answer at most {MAX_ANSWER_CHARS}. "
              "Keep a list the message uses for steps or parallel items, and keep each command the user may run in its "
              "own fenced block: never fold a list into a sentence or a fenced command into inline code. "
              "When `last_assistant_message` is empty, return {\"ok\": true}. "
              "A block costs the user a second copy of the message on screen, so flag only a violation that changes "
              "what the user understands or does: an unanswered question, a false or missing fact, a step the user "
              "must take that the message hides, a merge left to the user with no step to try the change when they can "
              "run or see it, a verdict left out. The agent alone knows the steps it may take: never ask it to take a "
              "step it leaves to the user, or to leave the user a step it took. Wording, voice, term links and phrasing preferences are not worth a "
              "rewrite: return {\"ok\": true} for them."),
    "fix": "rewrite your last chat message: ...",
}

JUDGES = (STOP_JUDGE,)


def judge_prompt(judge: dict) -> str:
    """The judge's prompt with its rules filled in; `$ARGUMENTS` stays for the hook input."""
    rules = "\n\n".join(source_text(source) for source in judge["sources"])
    leave_out = LEAVE_OUT.format(ids=", ".join(judge["left_out"])) if judge["left_out"] else ""
    return FRAME.format(rules=rules, leave_out=leave_out, **judge)
