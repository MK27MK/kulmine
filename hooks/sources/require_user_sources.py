#!/usr/bin/env python3
"""Hold the agent to the sources the user gives: open each link, and stop when a source fails to open.

The sources are the links in the words the user typed this turn, and the files and folders those words name that
exist on disk or look like a path (a folder and a suffix) (a word starting with `@` is already attached by Claude Code).
A source counts as opened when a tool call of the turn names it (`is_named`) and returns without error, and as failed
when no such call succeeded and one whose only job is to open it (a read, a fetch, an MCP tool, a lone `curl` or `wget`)
returned an error, or a shell command that prints it found no such file. Chosen by `hook_event_name`:

- `PreToolUse` on `Edit|Write|NotebookEdit`: denies the edit while a source failed, so the agent stops before it
  works without the source, unless the edit itself writes the source (a link to insert, a file to create).
- `Stop`: sends the agent back when a source failed and the final message does not name it, every attempt; and once,
  when the session never opened a link: whether the user gave it to consult or as text of the task is a question of
  meaning, so the agent decides it, and sending the same message again ends it. A file merely named and never opened
  passes: a path in a sentence is often context, not a request to read. Code, `>` quotes, HTML and the blocks an app
  adds hold no sources. After the agent's answer to the user, a report of another session or a finished background
  task starts it again: its next messages are checked only against the words the user typed meanwhile.

The rules live in `rules.md` beside this script; the agent meets them only through this hook.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shell  # noqa: E402
from transcript import FENCE, entries_of, own_words, texts_in, typed_words  # noqa: E402

OPENING_TOOLS = {"Read", "WebFetch", "NotebookRead"}
URL = re.compile(r"https?://[^\s<>\"'`)\]]+")
PATH_WORD = re.compile(r"[\w.~@-]*/[\w./~@-]*|[\w-]+\.[A-Za-z]\w{0,5}")
TRAILING = ".,;:!?"
INLINE_CODE = re.compile(r"`[^`\n]+`")
QUOTE = re.compile(r"^[ \t]*>.*", re.M)
# An element on lines of its own: HTML to insert, or a block an app adds under any name, such as an imported issue.
ELEMENT_TAG = re.compile(r"(?:^|(?<=>))[ \t]*<((?!command-(?:name|args)\b)[A-Za-z][\w-]*)\b([^<>]*)>", re.M)
TAG = re.compile(r"</?(?!https?:)[A-Za-z][^<>\n]*>")
# The app writes the whole message that carries a comment left on an artifact.
ARTIFACT_COMMENT = re.compile(r"^\[Artifact comment sent to Claude\].*", re.M | re.S)
TRACKING_PARAMETER = re.compile(r"utm_\w+=|\w*clid=|igsh(?:id)?=|si=|ref(?:_src)?=")
GITHUB_PAGE = re.compile(r"github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?(?:/(?:pull|issues)/(\d+)|/blob/[^/]+(/.+)|/|$)")
# A part of a link that names its page alone: an issue's key, as in `/issue/SHOP-12/`, or the id of a document.
IDENTIFIER = re.compile(r"(?<=/)[A-Z][A-Z0-9]*-\d+(?=/|$)|(?=\w*(?:\d|[a-z][A-Z]))\w{10,}")
NO_FILE_LINE = re.compile(r"^.*no such file or directory.*$", re.I | re.M)
EDIT_REASON = ("kulmine: SOURCE002 The user gave {sources}, and it failed to open. If the user wants you to create it, create it "
               "first. Otherwise stop here: tell the user in chat which source failed and why, before any work without "
               "the source.")
STOP_REASON = "kulmine: {problems}. Then rewrite your last chat message."


def calls_of(entries: list[dict]) -> list[tuple[dict, bool | None, str]]:
    """Each tool call of the entries, with whether it returned an error (None while it has no result yet) and the text
    it returned."""
    calls, answers_by_id = [], {}
    for entry in entries:
        content = (entry.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                calls.append(block)
            elif block.get("type") == "tool_result":
                answers_by_id[block.get("tool_use_id")] = bool(block.get("is_error")), "\n".join(texts_in(block))
    return [(call, *answers_by_id.get(call.get("id"), (None, ""))) for call in calls]


def sources(words: str, cwd: Path) -> tuple[list[str], list[str]]:
    """The links and the files the user's own words name: those on disk, and paths with a folder and a suffix that
    may be missing, so a failed read of them counts."""
    typed = own_words(ARTIFACT_COMMENT.sub("", words), ELEMENT_TAG)
    for text_of_the_task in (FENCE, QUOTE, INLINE_CODE, TAG):
        typed = text_of_the_task.sub(" ", typed)
    links = list(dict.fromkeys(match.rstrip(TRAILING) for match in URL.findall(typed)))
    without_links = URL.sub(" ", typed)
    files = []
    for word in PATH_WORD.findall(without_links):
        word = word.rstrip(TRAILING)
        if word.startswith("@") or word in files:
            continue
        path = Path(word).expanduser()
        if not path.is_absolute():
            path = cwd / path
        if len(word) > 2 and (path.exists() or ("/" in word and path.suffix)):
            files.append(word)
    return links, files


def link_spellings(link: str) -> list[str]:
    """The ways a text can name the page of the link, as patterns: its address as typed, or without `www.`, fragment and
    tracking parameters; the identifier it holds; on GitHub the repository, the file, or the number of the issue or pull
    request."""
    address = re.sub(r"^https?://", "", unquote(link)).rstrip("/")
    page, _, query = address.partition("#")[0].partition("?")
    parameters = [parameter for parameter in query.split("&") if parameter and not TRACKING_PARAMETER.match(parameter)]
    page = "?".join(filter(None, [re.sub(r"^www\.", "", page).rstrip("/"), "&".join(parameters)]))
    patterns = [re.escape(address), re.escape(page),
                *(rf"(?<!\w){identifier}(?!\w)" for identifier in IDENTIFIER.findall("/" + page.partition("/")[2]))]
    if on_github := GITHUB_PAGE.match(page):
        repository, number, file = on_github.groups(default="")
        patterns += [rf"(?i:\bpr\b|pull|issue).*\b{number}\b"] if number else [re.escape(repository)]
        patterns += [rf"{re.escape(file)}\b"] if file else []
    return patterns


def absolute_path(file: str, cwd: Path) -> str:
    return os.path.normpath(cwd / Path(file).expanduser())


def is_named(source: str, text: str, cwd: Path) -> bool:
    """Whether the text names the source: a link in one of its spellings, a file as typed or by its absolute path."""
    if URL.fullmatch(source):
        return any(re.search(spelling, unquote(text)) for spelling in link_spellings(source))
    return source in text or absolute_path(source, cwd) in text


def opens(call: dict) -> bool:
    """Whether the call's only job is to open what it names: a read, a fetch, an MCP tool, a shell command that is
    one `curl` or `wget`. Any other shell command fails for many reasons (a failing test after a `head`, a `grep`
    with no match, a hook's denial), so only its text tells about the source (`finds_no_file`)."""
    name = str(call.get("name"))
    if name == "Bash":
        commands = shell.invocations(str((call.get("input") or {}).get("command") or ""))
        return len(commands) == 1 and Path(commands[0][0]).name in {"curl", "wget"}
    return name in OPENING_TOOLS or name.startswith("mcp__")


def finds_no_file(source: str, call: dict, answer: str, cwd: Path) -> bool:
    """Whether the call is a shell command that prints the source and found no such file. The command may end well all
    the same, as `cat docs/style.md; ls` does."""
    if call.get("name") != "Bash" or URL.fullmatch(source):
        return False
    command = str((call.get("input") or {}).get("command") or "")
    printed_paths = map(os.path.normpath, shell.read_paths(command, str(cwd)))
    return absolute_path(source, cwd) in printed_paths and any(
        Path(source).name in line for line in NO_FILE_LINE.findall(answer))


def status(source: str, calls: list[tuple[dict, bool | None, str]], cwd: Path) -> str:
    """`opened` when a call naming the source succeeded, `failed` when only calls that failed to open it name it,
    `untouched` when no call names it."""
    naming = [(call, is_error, finds_no_file(source, call, answer, cwd)) for call, is_error, answer in calls
              if is_named(source, f"{call.get('name')} {json.dumps(call.get('input'), ensure_ascii=False)}", cwd)]
    if not naming:
        return "untouched"
    if any(is_error is False and not is_missing for _, is_error, is_missing in naming):
        return "opened"
    if any(is_missing or is_error and opens(call) for call, is_error, is_missing in naming):
        return "failed"
    return "opened"


def pronoun(names: list[str]) -> str:
    return "it" if len(names) == 1 else "them"


def listing(names: list[str]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def check(event: dict) -> dict | None:
    cwd = Path(event.get("cwd") or os.getcwd())
    entries = entries_of(event.get("transcript_path"))
    words, start = typed_words(entries, since_answer=event.get("hook_event_name") == "Stop")
    calls = calls_of(entries[start + 1:])
    links, files = sources(words, cwd)
    failed = [source for source in links + files if status(source, calls, cwd) == "failed"]
    if event.get("hook_event_name") == "PreToolUse":
        this_edit = json.dumps(event.get("tool_input"), ensure_ascii=False)
        unused = [source for source in failed if not is_named(source, this_edit, cwd)]
        if not unused:
            return None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": EDIT_REASON.format(sources=listing(unused))}}
    message = str(event.get("last_assistant_message") or "")
    unnamed = [source for source in failed if not is_named(source, message, cwd) and Path(source).name not in message]
    unopened = [] if event.get("stop_hook_active") else [
        link for link in links if status(link, calls, cwd) == "untouched"
        and status(link, calls_of(entries[:start]), cwd) != "opened"]
    problems, faults = [], []
    if unnamed:
        problems.append(f"SOURCE003 {listing(unnamed)} failed to open: tell the user which source failed and why")
        faults.append(f"the reply leaves out that {listing(unnamed)} failed to open")
    if unopened:
        faults.append(f"the agent never opened {listing(unopened)}")
        problems.append(f"SOURCE001 The user gave {listing(unopened)} and you never opened {pronoun(unopened)}: if the user gave "
                        f"{pronoun(unopened)} to consult, open {pronoun(unopened)} and use {pronoun(unopened)}; if "
                        f"{pronoun(unopened)} {'is' if len(unopened) == 1 else 'are'} only text of the task (a link to "
                        f"insert, an address to set, an example), send the same message again")
    if not problems:
        return None
    return {"decision": "block", "reason": STOP_REASON.format(problems="; ".join(problems)), "fault": ", ".join(faults)}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict):
        return
    decision = check(event)
    if decision:
        print(json.dumps(decision, ensure_ascii=False))


if __name__ == "__main__":
    main()
