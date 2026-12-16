#!/usr/bin/env python3
"""Send the agent back to rewrite a final chat message that is too long for the kind of turn it closes.

`Stop`: reads the agent's last message and the turn it closes from the transcript, then picks a limit:

- **Page**: the message links a published page (an Artifact URL), whether this turn wrote it or a subagent or another
  session did. The message is the link and one sentence with the result: no lists, headings or tables, at most
  `MAX_PAGE_CHARS` characters of prose. A bare link is sent back too: the user learns the result without opening it.

- **Report of finished work**: the user's prompt asks nothing (no `?`) and the turn changed something (an edit, a
  write, a published page, a commit, a write through an MCP tool, a shell command that writes). The reply is the
  result and the next step: no lists, headings or tables, at most `MAX_REPORT_CHARS` characters of prose.
- **Answer**: every other turn. Markdown is allowed; past `MAX_ANSWER_CHARS` characters of prose the content
  belongs in a `kulmine:pages` page.

Prose is the message without code blocks, inline code, URLs and `>` quotes of the user's words. A code block longer
than `MAX_CODE_LINES` lines is always sent back. With `stop_hook_active` it does not block again, so a second wrong
attempt does not become a loop. Silent with `KULMINE_STYLE=off`.
"""

import json
import os
import re
import sys

MAX_PAGE_CHARS = 200
MAX_REPORT_CHARS = 300
MAX_ANSWER_CHARS = 1500
MAX_CODE_LINES = 12

FENCE = re.compile(r"^```.*?^```[ \t]*$", re.M | re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"https?://\S+")
PAGE_LINK = re.compile(r"https?://claude\.ai/(?:code/)?(?:public/)?artifacts?/[\w-]+\S*")
MARKDOWN_PAGE_LINK = re.compile(r"\[[^\]]*\]\(\s*" + PAGE_LINK.pattern + r"\s*\)")
LIST = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+\S")
HEADING = re.compile(r"^\s*#{1,6}\s")
TABLE = re.compile(r"^\s*\|.*\|\s*$")
# Text that reached the prompt without being the user's own words: pasted blocks, reminders, attachments.
NOT_TYPED = re.compile(r"<(pasted_content|system-reminder|attachment)\b[^>]*>.*?</\1\b[^>]*>", re.S)

WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
WRITE_MCP = re.compile(r"^mcp__.*__(save|create|update|delete|edit|write|publish|upload|send|merge)", re.I)
WRITE_SHELL = re.compile(
    r"\bgit\s+(commit|push|merge|rebase|reset|checkout|switch)\b|\bsed\s+-i|\b(rm|mv|cp|tee|mkdir|touch)\s"
    r"|>>?\s*(?!/dev/null)[\w./~$\"']"
)

PAGE_REASON = (
    "kulmine: your last chat message links a page and {problem}. When the turn produces, updates or passes on a page, "
    "the chat message is one sentence with the result, at most {limit} characters, and the page's link: the steps "
    "and the open points are in the page. If something in the text is missing from the page, add it to the page and "
    "republish it. Then rewrite the message, in the language of the user's last message; do not apologize and do "
    "not repeat the old text."
)
REPORT_REASON = (
    "kulmine: the user asked for a change and this turn made it, so your last chat message is a report of finished "
    "work, and it {problem}. Rewrite it as one plain sentence of at most {limit} characters, with no list, heading or "
    "table: the result and the step the user takes next (\"Done.\" is enough when there is none). Keep a "
    "contradiction you found between the code and a doc, issue or glossary term, naming that file or term: the user "
    "has to fix it. Leave out the "
    "method, how it works, ranges, caveats and what you did not test. If the user really needs the details, put them "
    "in a page with `kulmine:pages` and write only its link instead. Write in the language of the user's last "
    "message, do not apologize and do not repeat the old text."
)
ANSWER_REASON = (
    "kulmine: your last chat message {problem}. Move the content into a page with `kulmine:pages` (or the fitting "
    "skill: interview-me, teaching, prototyping, researching), publish it and leave in chat only its link. Write in "
    "the language of the user's last message, do not apologize and do not repeat the old text."
)


def prose_of(text: str) -> str:
    """The message's own words: no code, no URLs, no `>` quotes of the user."""
    without_code = FENCE.sub("", text)
    lines = [line for line in without_code.splitlines() if not line.lstrip().startswith(">")]
    prose = INLINE_CODE.sub("C", "\n".join(lines))
    prose = MARKDOWN_LINK.sub(r"\1", prose)
    return URL.sub("L", prose)


def words_beside_page_link(text: str) -> str | None:
    """The message's text other than its page links, or None when it links no page."""
    if not PAGE_LINK.search(text):
        return None
    without_links = PAGE_LINK.sub(" ", MARKDOWN_PAGE_LINK.sub(" ", text))
    return re.sub(r"\s+", " ", without_links).strip(" \t\n:.-–—→()[]<>*_")


def page_problems(text: str, words: str) -> list[str]:
    """What breaks the page message form: the link plus one sentence with the result."""
    if not words:
        return ["has no sentence with the result"]
    prose = prose_of(text)
    found = []
    lines = prose.splitlines()
    if any(LIST.match(line) or HEADING.match(line) or TABLE.match(line) for line in lines):
        found.append("contains a list, a heading or a table")
    n_of_chars = len(re.sub(r"\s+", " ", prose).strip())
    if n_of_chars > MAX_PAGE_CHARS:
        found.append(f"is {n_of_chars} characters long, over the limit of {MAX_PAGE_CHARS}")
    return found


def problems(text: str, is_report: bool) -> list[str]:
    found = []
    for block in FENCE.findall(text):
        if len(block.strip().splitlines()) - 2 > MAX_CODE_LINES:
            found.append(f"has a code block longer than {MAX_CODE_LINES} lines")
            break
    prose = prose_of(text)
    lines = prose.splitlines()
    if is_report:
        if any(LIST.match(line) for line in lines):
            found.append("contains a list")
        if any(HEADING.match(line) for line in lines):
            found.append("contains a heading")
        if any(TABLE.match(line) for line in lines):
            found.append("contains a table")
    n_of_chars = len(re.sub(r"\s+", " ", prose).strip())
    limit = MAX_REPORT_CHARS if is_report else MAX_ANSWER_CHARS
    if n_of_chars > limit:
        found.append(f"is {n_of_chars} characters long, over the limit of {limit}")
    return found


def typed_text(content) -> str | None:
    """The words the user typed in a transcript `user` entry, or None for tool results and injected messages."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list) or any(b.get("type") == "tool_result" for b in content):
        return None
    texts = [b.get("text", "") for b in content if b.get("type") == "text"]
    return "\n".join(texts) if texts else None


def is_writing_tool(tool_use: dict) -> bool:
    name = tool_use.get("name", "")
    tool_input = tool_use.get("input") or {}
    if name in WRITE_TOOLS or WRITE_MCP.match(name):
        return True
    if name == "Artifact":
        return tool_input.get("action", "publish") in ("publish", "delete")
    if name == "Bash":
        return bool(WRITE_SHELL.search(str(tool_input.get("command", ""))))
    return False


def read_turn(path: str | None) -> tuple[str, str, bool]:
    """From the transcript: the user's prompt, the final text after the last tool call, and whether the turn wrote."""
    if not path:
        return "", "", False
    try:
        with open(path, encoding="utf-8") as f:
            entries = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return "", "", False
    prompt, final_parts, has_written, is_final_text = "", [], False, True
    for entry in reversed(entries):
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user" and not entry.get("isMeta"):
            typed = typed_text(content)
            if typed is not None and typed.strip():
                prompt = typed
                break
            continue
        if entry.get("type") != "assistant" or not isinstance(content, list):
            continue
        tool_uses = [b for b in content if b.get("type") == "tool_use"]
        if tool_uses:
            is_final_text = False
            has_written = has_written or any(is_writing_tool(b) for b in tool_uses)
        elif is_final_text:
            final_parts.extend(b.get("text", "") for b in reversed(content) if b.get("type") == "text")
    return prompt, "\n\n".join(reversed(final_parts)), has_written


def is_question(prompt: str) -> bool:
    typed = FENCE.sub("", NOT_TYPED.sub("", prompt))
    return "?" in typed


def main() -> None:
    if os.environ.get("KULMINE_STYLE") == "off":
        return
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or event.get("stop_hook_active"):
        return
    prompt, final_text, has_written = read_turn(event.get("transcript_path"))
    message = event.get("last_assistant_message")
    if not isinstance(message, str):
        message = final_text
    words = words_beside_page_link(message)
    if words is not None:
        found = page_problems(message, words)
        if found:
            reason = PAGE_REASON.format(problem=", ".join(found), limit=MAX_PAGE_CHARS)
            print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
        return
    is_report = has_written and not is_question(prompt)
    found = problems(message, is_report)
    if found:
        template = REPORT_REASON if is_report else ANSWER_REASON
        reason = template.format(problem=", ".join(found), limit=MAX_REPORT_CHARS)
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


if __name__ == "__main__":
    main()
