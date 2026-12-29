#!/usr/bin/env python3
"""The model judges of the rules only a model can check, and the prompts they get.

Each hook keeps the rules it enforces in its own `rules.md`, and the agent meets them only as the hook's feedback.
Code checks what it can compute (`hooks/chat/check_final_message.py`, `hooks/writing/check_written_text.py`,
`hooks/writing/deny_unchecked_shell_writes.py`, `hooks/context/deny_approval_writes.py`); a model judges the rest of
`hooks/chat/rules.md` and `hooks/writing/rules.md` at the point where each text leaves the agent:

- `STOP_JUDGE`: the chat message that ends the turn, against the chat rules and the writing rules
  (`hooks/stop/end_turn.py`).
- `EDIT_JUDGE`: the text an edit adds to a file, against the writing rules, the coding rules and the chat rules' page
  section, chosen by the file's type (`hooks/judge/judge_text.py`).
- `HARNESS_EDIT_JUDGE`: the text an edit adds to a harness file, a file that instructs an agent, against the writing
  rules and the rules for instructing agents (`hooks/instructions/rules.md`), chosen by the file's path in code
  (`hooks/instructions/harness_files.py`).
- `SKILL_NOTE_JUDGE`: the skill notes the agent writes in its branch of the user's KB, against the rules for the agent's
  notes (`hooks/kb/rules.md`), whole and after each edit or commit (`hooks/kb/check_agent_notes.py`).
- `PUBLISH_JUDGE`: the text a commit, merge, tag, pull request, issue, release, or an MCP tool that writes an issue, a
  comment, a document or an update will publish, against the writing rules (`hooks/judge/judge_text.py`).

No judge is a prompt hook: a prompt hook keeps no state, so it judges every rewrite from scratch and can raise a new
fault each time without end. The hooks call each judge from code (`call_judge.py`), keep its findings per turn and
cap the blocks. Each prompt reads the rules files when it is built, so a change to them takes effect at once.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hooks" / "chat"))
from check_final_message import MAX_ANSWER_CHARS, MAX_PAGE_CHARS, MAX_REPORT_CHARS  # noqa: E402
CHAT = "hooks/chat/rules.md"
PAGE = f"{CHAT}#In an HTML page"
WRITING = "hooks/writing/rules.md#Writing"
CODING = "hooks/writing/rules.md#Coding"
HARNESS = "hooks/instructions/rules.md"

FRAME = """You are kulmine's judge. kulmine promises its user that {surface} follows the rules below. Judge only {target}, and only against these rules.

<rules>
{rules}
</rules>

The hook input, as JSON: $ARGUMENTS

{scope}
Flag only a violation you can quote word for word and tie to one rule, and propose only rewrites that keep every fact of the text true: a rule never turns a true negative statement into a false positive one. A rule that, by its own words, does not apply to this kind of text is not broken. Return {{"ok": true}} when no rule is broken. Otherwise return {{"ok": false, "reason": "kulmine: {fix}"}}, with the reason listing each violation as the quoted words, the rule they break and the rewrite that follows it, and asking for the rewrite without a mention of this check."""

LISTED_VIOLATIONS = ("List each violation in `violations`: `quote` copied character for character from the judged "
                     "text, `rule` the rule it breaks, `rewrite` the text that replaces the quote.")
ISSUE_IDS_PASS = "An issue ID such as `ABC-12` is known to its readers and needs no definition. "

# The judge of the chat message that ends a turn. `hooks/stop/end_turn.py` calls it from code, once per turn, because
# a prompt hook keeps no state between the attempts of a turn and so finds new faults in every rewrite.
STOP_JUDGE = {
    "surface": "every chat message the agent ends a turn with",
    "target": "`last_assistant_message`, the chat message the user reads, in the light of `user_request`, the words the "
              "user typed this turn",
    "sources": [CHAT, WRITING],
    "scope": ("Code already checks the message's length, its lists, headings and tables, em dashes, the titles "
              "of cited issues and the `>` quotes: leave those out. The message is written in the user's language; "
              "judge it in that language. "
              "What the user asked about is never session noise: a message about hooks answers a request about hooks. "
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

# The judge of the text an edit adds to a file. `hooks/judge/judge_text.py` calls it from code, once per file and turn
# while the file's findings are open.
EDIT_JUDGE = {
    "surface": "every file the agent writes",
    "target": "the text this edit added: `tool_input.new_string` for an Edit, `tool_input.content` for a Write",
    "sources": [WRITING, CODING, PAGE],
    "scope": ("Pick the rules by the extension of `tool_input.file_path`: Markdown and HTML against the writing "
              "rules, and an HTML page also against the page section of the chat rules, judging its visible text and "
              "not its markup, scripts or styles; code against the coding rules, and its comments and user-facing "
              "strings against the writing rules; JSON against the writing rules, judging only the "
              "values a person reads. For an Edit, judge only the words of `new_string` that `tool_input.old_string` did not have. Code already checks em dashes and forbidden variable names: "
              "leave those out. When the hook input has `new_hook_name`, the edit created that file in a folder of agent "
              "hooks: judge the file's name first, against the rule on hook names. A name whose first word is no "
              "imperative verb (`formatter.py`, `secrets_guard.sh`, `session_logger.py`) is a violation: `quote` is "
              "`new_hook_name` and `rewrite` the new file name. A file without code that reads a hook event is a module "
              "other files import, and keeps its name. "
              + ISSUE_IDS_PASS + LISTED_VIOLATIONS),
    "fix": "fix the text you just wrote in <file> with another edit: ...",
}

# The judge of the text an edit adds to a harness file: `hooks/judge/judge_text.py` picks it over `EDIT_JUDGE` for
# the paths `hooks/instructions/harness_files.py` recognizes.
HARNESS_EDIT_JUDGE = {
    "surface": "every harness file the agent writes, the files that instruct an agent",
    "target": EDIT_JUDGE["target"],
    "sources": [WRITING, HARNESS],
    "scope": ("The file at `tool_input.file_path` instructs an agent: judge the added text against the writing rules "
              "and the harness file rules. A placement rule is broken only when the added text itself shows it, "
              "since you see this edit and not the other files. For an Edit, judge only the words of `new_string` "
              "that `tool_input.old_string` did not have. Code already checks em dashes: leave those out. "
              + ISSUE_IDS_PASS + LISTED_VIOLATIONS),
    "fix": EDIT_JUDGE["fix"],
}

# The judge of a whole skill note the agent writes for its own next sessions in its branch of the user's KB.
# `hooks/kb/check_agent_notes.py` calls it from code, in place of `EDIT_JUDGE`: the rules for docs ask for definitions
# and context, and the reader of this note is an agent of the field.
SKILL_NOTE_JUDGE = {
    "surface": "the skill notes the agent keeps in the KB for its next sessions",
    "target": "`note`, the whole text of a skill note: the instructions for one kind of task, with or without phases",
    "sources": ["hooks/kb/rules.md#Skill notes"],
    "scope": ("Judge the text below the frontmatter, in its own language. Code already checks the frontmatter, the links, "
              "the length and the labels of the phases: leave those out. A line breaks the rules when it tells the story of "
              "one task (its client, its files, its measurements before and after, its votes or its defects), or when it "
              "holds only for that task's material without saying so. In a note with phases, a detail outside the phases breaks them when "
              "it serves one phase alone. These are fine: a step, a question a phase asks, a threshold for "
              "every task, the name of a book, a standard, a tool or a source, a link, an example of a few words, and a "
              "criterion you would only word better. "
              + LISTED_VIOLATIONS + " Write in `rewrite` the general criterion the quote holds, in the note's language, "
              "or an empty string when it holds none."),
    "fix": "rewrite the note: ...",
}

# The judge of the text a tool call will publish. `hooks/judge/judge_text.py` calls it from code before the call runs.
PUBLISH_JUDGE = {
    "surface": "every commit message, pull request, issue, release, comment and document the agent publishes",
    "target": ("the text this tool call will publish: the commit, merge or tag message, the pull request's, issue's "
               "or release's title and body, or the comment's or document's text in `tool_input`"),
    "sources": [WRITING],
    "scope": ("Judge the prose only, not code, paths, identifiers or quoted output. The markers of a commit convention "
              "are identifiers too, known to their readers: a prefix such as `fix(api):`, the label in parentheses "
              "that ends a subject, a trailer such as `Fixes ABC-12`. " + ISSUE_IDS_PASS + "A call that publishes no "
              "prose: return {\"ok\": true}. " + LISTED_VIOLATIONS),
    "fix": "rewrite the text, then call the tool again: ...",
}

def without_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def source_text(source: str) -> str:
    """The file's text without frontmatter, or only the section whose heading the source names after `#`, up to the
    next heading of the same or a higher level."""
    path, _, section = source.partition("#")
    text = without_frontmatter((ROOT / path).read_text(encoding="utf-8")).strip()
    if section:
        heading = re.search(rf"^(#+) {re.escape(section)}$", text, re.M)
        if not heading:
            return ""
        level = len(heading.group(1))
        following = re.compile(rf"^#{{1,{level}}} ", re.M).search(text, heading.end())
        text = text[heading.start():following.start() if following else len(text)].strip()
    return text


def judge_prompt(judge: dict) -> str:
    """The judge's prompt with its rules filled in; `$ARGUMENTS` stays for the hook input."""
    rules = "\n\n".join(source_text(source) for source in judge["sources"])
    return FRAME.format(rules=rules, **judge)
