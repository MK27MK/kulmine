#!/usr/bin/env python3
"""Send the agent back to rewrite a final chat message that is too long for the kind of turn it closes.

`Stop`: reads the agent's last message and the turn it closes from the transcript, then picks a limit:

- **Page**: the message links a page of kulmine's web app (`http://127.0.0.1:<port>/pages/…`), whether this turn wrote it or a subagent or another
  session did. The message is the link and one sentence with the result: no lists, headings or tables, at most
  `MAX_PAGE_CHARS` characters of prose. A bare link is sent back too: the user learns the result without opening it.

- **Report of finished work**: the user's prompt asks for no answer and the turn changed something (an edit, a
  write, a commit, a write through an MCP tool, a shell command that writes) with a call that did
  not fail. A `?` asks for an answer. Without one, a model tells an opinion or an explanation the user wants from a
  change (`asks_for_answer`), only for a reply that breaks the form of a report. The reply is the
  result and the steps left to the user: no headings or tables, at most `MAX_REPORT_CHARS` characters of prose; the steps the user
  takes may form a short list.
- **Answer**: every other turn. Markdown is allowed; past `MAX_ANSWER_CHARS` characters of prose the content
  belongs in a `kulmine:pages` page.

Prose is the message without code blocks, inline code, URLs, `>` quotes and the titles of the issues it cites. A code
block longer than `MAX_CODE_LINES` lines, an em dash in the prose, a free relative clause in place of a noun ("what the
user knows", `hooks/writing/stand_ins.py`), an issue of the project's tracker team cited for the first time with no title
in parentheses after its ID and a `>` quote whose words the agent read nowhere in the session are always
sent back to be rewritten in place, and so is a reply with no `>` quote to a prompt that asks two or more questions (two `?` in the typed
words): the agent quotes each request, or sends the reply again unchanged when the questions are one request. A
message that asks the user two or more questions (two `?` in its prose) is sent back to `kulmine:interviewing`. Every
problem it names comes from code and can be fixed, so it reports each wrong attempt, `stop_hook_active` or not.
`hooks/stop/end_turn.py` runs it and decides whether to block: it merges these problems with the model check's and caps the
attempts per turn.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HOOKS), str(HOOKS / "judge")]
from call_judge import ask_judge  # noqa: E402
from guides.inject_languages import pages  # noqa: E402
from settings import project  # noqa: E402
from transcript import FENCE, is_quote, own_words, read_turn  # noqa: E402
from writing.stand_ins import new_stand_ins, problem as stand_in_problem  # noqa: E402

MAX_PAGE_CHARS = 200
MAX_REPORT_CHARS = 300
MAX_ANSWER_CHARS = 1500
MAX_CODE_LINES = 12
REQUEST_TIMEOUT_SECONDS = 40

INLINE_CODE = re.compile(r"`[^`\n]*`")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"https?://\S+")
PAGE_LINK = re.compile(r"https?://(?:127\.0\.0\.1|localhost|\[::1\]):\d+/pages/\S+")
MARKDOWN_PAGE_LINK = re.compile(r"\[[^\]]*\]\(\s*" + PAGE_LINK.pattern + r"\s*\)")
LIST = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+\S")
HEADING = re.compile(r"^\s*#{1,6}\s")
TABLE = re.compile(r"^\s*\|.*\|\s*$")
# An issue's ID, the end of its bold or link markup, and its title in parentheses, which may hold parentheses itself.
TITLED_ISSUE = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]*-\d+[*_\]]*)\s*\((?:[^()\n]|\([^()\n]*\))+\)")
# An em dash written as an HTML entity renders as one.
EM_DASH_ENTITY = re.compile(r"&(?:mdash|#8212|#x2014);", re.I)

REQUEST_PROMPT = """Below are the messages a user typed to a coding agent, in any language and often without question marks. Tell whether they ask for a text to read as the answer.

Return {"ok": true} when at least one message asks for the agent's opinion, advice, judgment, comparison, explanation, analysis or a fact, as in "tell me which one you would pick" or "explain how the cache works", also beside a request for a change.
Return {"ok": false} when the messages ask only for work whose result is a changed file, page, issue, setting or running program, as in "fix the total" or "write the guide", or only approve or comment. A request to look into a fault and fix it is work too.

The messages, as a JSON string: """

PAGE_REASON = (
    "kulmine: your last chat message links a page and {problem}. When the turn produces, updates or passes on a page, "
    "the chat message is one sentence with the result, at most {limit} characters, and the page's link: the steps "
    "and the open points are in the page. If something in the text is missing from the page, add it to the page and "
    "open it again. Then rewrite the message, in the language of the user's last message; do not apologize, do not "
    "mention this check and do "
    "not repeat the old text."
)
REPORT_REASON = (
    "kulmine: the user asked for a change and this turn made it, so your last chat message is a report of finished "
    "work, and it {problem}. Rewrite it in at most {limit} characters of prose, with no heading or "
    "table: the result and the steps you leave to the user, with the one to try a change they merge, as a short list when "
    "there are several (\"Done.\" is enough when there is none). Keep a contradiction you found between the code and a "
    "doc, issue or glossary term, naming that file or term: the user has to fix it. Keep each result the user already had that your change altered (a total that was 104.90 and is now "
    "100.00). Keep your reason for leaving the field's standard and the line on the features an MVP leaves out, "
    "one sentence each. Leave out the method, how it works, ranges, caveats and what you did not test. If the user "
    "really needs the details, put them in a page with `kulmine:pages` and write only its link instead. Write in the "
    "language of the user's last message, do not apologize, do not mention this check and do not repeat the old text."
)
REWRITE_REASON = ("kulmine: your last chat message {problem}. Rewrite it in the language of the user's last message; do "
                  "not apologize, do not mention this check and do not repeat the old text.")
ANSWER_REASON = (
    "kulmine: your last chat message {problem}. Move the content into a page with the skill that fits it: "
    "`kulmine:self-improvement` for an explanation of a concept, a method or a convention (a why question, a "
    "comparison of two methods), `kulmine:interviewing` for questions, `kulmine:prototyping` for options, "
    "`kulmine:researching` for research, `kulmine:pages` for anything else. Open it and leave in chat only its "
    "link. Write in the language of the user's last message, do not apologize, do not mention this check and do not "
    "repeat the old text."
)


def prose_with_titles(text: str) -> str:
    """The message without code, URLs and `>` quotes of the user, with the titles of the issues it cites."""
    without_code = FENCE.sub("", text)
    lines = [line for line in without_code.splitlines() if not line.lstrip().startswith(">")]
    prose = INLINE_CODE.sub("C", "\n".join(lines))
    prose = MARKDOWN_LINK.sub(r"\1", prose)
    return URL.sub("L", prose)


def prose_of(text: str) -> str:
    """The message's own words: no code, no URLs, no `>` quotes of the user, no titles of cited issues, whose length,
    dashes and question marks the agent does not choose."""
    return TITLED_ISSUE.sub(r"\1", prose_with_titles(text))


def untitled_issues(text: str, team: str) -> list[str]:
    """The IDs of `team`'s issues whose first mention in the message has no title in parentheses after it."""
    prose = prose_with_titles(text)
    first_mentions: dict[str, re.Match] = {}
    for mention in re.finditer(rf"(?<![\w-]){re.escape(team)}-\d+\b", prose):
        first_mentions.setdefault(mention.group(0), mention)
    return [issue for issue, mention in first_mentions.items() if not TITLED_ISSUE.match(prose, mention.start())]


def tracker_team(cwd: str | None) -> str | None:
    """The key that starts the IDs of the project's issues (`tracker.team` in `.kulmine/config.json`), or None."""
    try:
        tracker = pages.config(project(Path(cwd or os.getcwd())))["tracker"]
    except (OSError, ValueError):
        return None
    return tracker["team"] if tracker else None


def words_beside_page_link(text: str) -> str | None:
    """The message's text other than its page links, or None when it links no page."""
    if not PAGE_LINK.search(text):
        return None
    without_links = PAGE_LINK.sub(" ", MARKDOWN_PAGE_LINK.sub(" ", text))
    return re.sub(r"\s+", " ", without_links).strip(" \t\n:.-–—→()[]<>*_")


def quote_lines(text: str) -> list[str]:
    """The `>` quote lines outside code blocks, without the marker."""
    lines = FENCE.sub("", text).splitlines()
    return [line.lstrip()[1:].strip() for line in lines if line.lstrip().startswith(">") and line.lstrip()[1:].strip()]


def always_problems(text: str, prompt: str, is_retry: bool = False, team: str | None = None,
                    transcript_path: str | None = None, unanswered_words: str | None = None) -> list[str]:
    """What breaks the style in any message: an em dash, an issue of `team` cited without its title, a quote found neither
    in the prompt nor in the rest of the transcript. The check for unquoted questions reads the part of the prompt that
    waits for an answer (`unanswered_words`). A retry (`stop_hook_active`) skips it, since its way out is sending the
    same message again, and so does an answer in a page, where the questions are answered.

    Each problem completes "the reply" and may end with a colon and its fix, for the agent alone (`request`)."""
    found = []
    untitled = untitled_issues(text, team) if team else []
    if untitled:
        found.append(f"cites {', '.join(untitled)} without the title (CHAT004): write the issue's title, as the tracker has it, "
                     "in parentheses after the ID (the title does not count toward the message's length)")
    if "\u2014" in prose_of(EM_DASH_ENTITY.sub("\u2014", text)):
        found.append("uses an em dash (TEXT014)")
    phrases = new_stand_ins(prose_of(text), user_words=own_words(prompt or ""))
    if phrases:
        found.append(f"breaks TEXT022 with {stand_in_problem(phrases)}")
    if prose_of(text).count("?") >= 2:
        found.append("has two or more questions (CHAT027): ask the ones meant for the user in a page with "
                     "`kulmine:interviewing`, and state the point of a rhetorical one instead of asking it")
    if prompt:
        typed = own_words(prompt)
        n_of_question_marks = prose_of(typed if unanswered_words is None else own_words(unanswered_words)).count("?")
        if n_of_question_marks >= 2 and not quote_lines(text) and not is_retry and not PAGE_LINK.search(text):
            found.append("answers a message with several questions without quoting each one verbatim with `>` above "
                         "its answer (CHAT023): if they are one request, send the same message again")
        misquoted = [line for line in quote_lines(text) if not is_quote(line, typed, transcript_path)]
        if misquoted:
            found.append(f"quotes with `>` words neither the user nor a source wrote (CHAT023): {misquoted[0][:60]!r}")
    return found


def page_problems(text: str, words: str) -> list[str]:
    """What breaks the page message form: the link plus one sentence with the result."""
    if not words:
        return ["lacks the sentence with the result (CHAT001)"]
    prose = prose_of(text)
    found = []
    lines = prose.splitlines()
    if any(LIST.match(line) or HEADING.match(line) or TABLE.match(line) for line in lines):
        found.append("contains a list, a heading or a table (CHAT009)")
    n_of_chars = len(re.sub(r"\s+", " ", prose).strip())
    if n_of_chars > MAX_PAGE_CHARS:
        found.append(f"is {n_of_chars} characters long, over the limit of {MAX_PAGE_CHARS} (CHAT008)")
    return found


def problems(text: str, is_report: bool) -> list[str]:
    found = []
    for block in FENCE.finditer(text):
        if len(block[0].strip().splitlines()) - 2 > MAX_CODE_LINES:
            found.append(f"has a code block longer than {MAX_CODE_LINES} lines (CHAT013)")
            break
    prose = prose_of(text)
    lines = prose.splitlines()
    if is_report:
        if any(HEADING.match(line) for line in lines):
            found.append("contains a heading (CHAT011)")
        if any(TABLE.match(line) for line in lines):
            found.append("contains a table (CHAT011)")
    n_of_chars = len(re.sub(r"\s+", " ", prose).strip())
    limit, rule_id = (MAX_REPORT_CHARS, "CHAT010") if is_report else (MAX_ANSWER_CHARS, "CHAT012")
    if n_of_chars > limit:
        found.append(f"is {n_of_chars} characters long, over the limit of {limit} ({rule_id})")
    return found


def is_question(prompt: str) -> bool:
    typed = FENCE.sub("", own_words(prompt))
    return "?" in typed


def asks_for_answer(prompt: str) -> bool:
    """Whether the user asks for an opinion or an explanation, by a question mark or, without one, in the judgment of a
    model. Without a verdict the request counts as one for a change."""
    if is_question(prompt):
        return True
    typed = own_words(prompt).strip()
    if not typed:
        return False
    verdict = ask_judge(REQUEST_PROMPT + json.dumps(typed, ensure_ascii=False), timeout_seconds=REQUEST_TIMEOUT_SECONDS)
    return bool(verdict and verdict["ok"])


def request(template: str, broken_rules: list[str], limit: int, reply: str = "the reply") -> dict:
    """The block response: `reason` gives the agent the problems with their fixes, `fault` gives the user the problems
    alone."""
    faults = ", ".join(problem.partition(": ")[0] for problem in broken_rules)
    return {"decision": "block", "reason": template.format(problem=", ".join(broken_rules), limit=limit),
            "fault": f"{reply} {faults}"}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict):
        return
    turn = read_turn(event.get("transcript_path"))
    message = event.get("last_assistant_message")
    if not isinstance(message, str):
        message = turn.final_text
    style_problems = always_problems(message, turn.words, bool(event.get("stop_hook_active")),
                                     tracker_team(event.get("cwd")), event.get("transcript_path"),
                                     turn.unanswered_words)
    words = words_beside_page_link(message)
    if words is not None:
        found = page_problems(message, words) + style_problems
        if found:
            print(json.dumps(request(PAGE_REASON, found, MAX_PAGE_CHARS, "the reply links a page and"), ensure_ascii=False))
        return
    report_problems, answer_problems = problems(message, is_report=True), problems(message, is_report=False)
    is_report = turn.has_written and report_problems != answer_problems and not asks_for_answer(turn.words)
    form_problems = report_problems if is_report else answer_problems
    found = form_problems + style_problems
    if found:
        template = REPORT_REASON if is_report else ANSWER_REASON if form_problems else REWRITE_REASON
        print(json.dumps(request(template, found, MAX_REPORT_CHARS), ensure_ascii=False))


if __name__ == "__main__":
    main()
