#!/usr/bin/env python3
"""`kulmine blame FILE[:LINE]`: from a line of code to the Claude Code session that wrote it and the request behind it.

`git blame` names the commit of a line, but the session that commits may only collect the work of another session or of a
subagent. So the author is the last edit of the file, before that commit, that added the line, or else the first shell
command that names the file and holds the line. The edits come from the transcripts Claude Code keeps on this computer:
first the ones of the sessions that ran in the repository and of the ones the commits' notes name (`note_commits.py`),
then, for a line they leave open, the ones of every other project.

A line no edit explains leads to the session that made its commit: the one in the note, the cloud session in the commit's
`Claude-Session` line, or the one whose `git commit` command gives the title in this repository when git dates the commit.
The rest was written by hand or on another computer, or its transcript is gone: Claude Code deletes them after
`cleanupPeriodDays`.

The transcripts' format is internal to Claude Code and changes between versions, so this script skips an entry it cannot
read.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from note_commits import REF  # noqa: E402
from repository import GIT, checkout, folders_of, git  # noqa: E402
from transcript import (Call, calls_in, entries_with, is_typed_entry, lines_of, own_words, parsed,  # noqa: E402
                        queued_prompt, seconds, session_transcripts, shortened, typed_text)

PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
BLAMED = re.compile(r"([0-9a-f]{40,64}) \d+ \d+")
NOTE = re.compile(r"Session: (\S+)(?:\nAgent: (\S+))?")
COMMITTING = re.compile(GIT + r"(commit|merge)\b")
MAX_COMMAND_SECONDS = 600  # The longest a command of the Bash tool runs.
# Shorter text, such as `return None`, is in many places by chance: alone it proves nothing.
MIN_DISTINCT_CHARS = 20
# Words that mark the transcript lines with the session's name or a typed message, to parse no other.
NAME_OR_MESSAGE = (b'"user"', b'"queued_command"', b'"custom-title"', b'"ai-title"')
# The notes Claude Code writes between the user's words: `<!-- reply 3 -->`, `[Request interrupted by user]`.
ADDED_NOTE = re.compile(r"<!--.*?-->|\[Request interrupted[^\]]*\]", re.S)
PASTED = re.compile(r"<pasted_content\b[^>]*>(.*?)</pasted_content", re.S)
# A slash command as typed. A skill's entry opens with its message, one of Claude Code's own commands with its name.
COMMAND = re.compile(r"\s*(<command-message>.*?</command-message>\s*)?<command-name>(.*?)</command-name>"
                     r"(?:\s*<command-message>.*?</command-message>)?(?:\s*<command-args>(.*?)</command-args>)?", re.S)
# A shorter request, such as "yes, go ahead", is shown with the last longer one before it.
MIN_REQUEST_CHARS = 30


class Line(NamedTuple):
    commit: str
    text: str


class Commit(NamedTuple):
    title: str
    previous_at: int  # The author time of the file's previous commit, or 0.
    authored_at: int
    committed_at: int  # The end of its second.
    file: str  # The blamed file's path in this commit.
    authors: list[tuple[str, str]]  # The session and agent of each paragraph in its note.
    cloud_session: str


class Edit(NamedTuple):
    at: float
    transcript: Path
    text: str  # The plain lines of the new text, or of the whole shell command.
    lines: set[str]  # The ones it wrote; none for a shell command, which may hold them inside a string.
    parts: set[str]  # The ones that only moved, or that may be only some words of a line of the file.
    is_compared: bool  # Whether the old text is known, so `lines` leaves out the ones that were there.


class Origin(NamedTuple):
    """What the lines of one entry of the answer share."""
    commit: str
    session: str
    agent: str = ""
    request: str = ""
    reopen: str = ""


def is_committed(sha: str) -> bool:
    """Whether `sha` names a commit: git gives an uncommitted line a hash of zeros."""
    return bool(sha.strip("0"))


def blamed(root: Path, file: str) -> tuple[list[Line], dict[str, Commit]]:
    """The lines of the file, and their commits by hash."""
    porcelain = git(root, "-c", "core.quotePath=false", "blame", "--porcelain", "--", file)
    if porcelain is None:
        if git(root, "cat-file", "-e", f"HEAD:{file}") is not None:
            sys.exit(f"kulmine blame: `git blame` fails on {file}")
        with (root / file).open(encoding="utf-8", errors="replace") as text:
            return [Line("0", line.strip()) for line in text], {"0": Commit("", 0, 0, sys.maxsize, file, [], "")}
    lines, fields_by_sha, sha = [], {}, ""
    for printed in porcelain.split("\n"):
        header = BLAMED.match(printed)
        if printed.startswith("\t"):
            lines.append(Line(sha, printed.strip()))
        elif header:
            sha = header[1]
            fields_by_sha.setdefault(sha, {})
        elif printed:
            key, _, field = printed.partition(" ")
            fields_by_sha[sha][key] = field
    # With `--parents`, git gives as a commit's parent the one that changed the file before it.
    history = git(root, "--literal-pathspecs", "log", "--parents", "--no-show-signature", f"--notes={REF}",
                  "--format=%x1e%H%x1f%at%x1f%P%x1f%N%x1f%(trailers:key=Claude-Session,valueonly)",
                  "--", *{fields["filename"] for fields in fields_by_sha.values()}) or ""
    details_by_sha = {sha: details for sha, *details in (record.split("\x1f") for record in history.split("\x1e")[1:])}
    newest_sha = next(iter(details_by_sha), "")
    commits = {}
    for sha, fields in fields_by_sha.items():
        # A line not committed yet comes after the newest commit.
        _, parents, note, trailer = details_by_sha.get(sha, ("", newest_sha, "", ""))
        previous_at, *_ = details_by_sha.get(parents.partition(" ")[0], (0,))
        commits[sha] = Commit(fields["summary"], int(previous_at), int(fields["author-time"]),
                              int(fields["committer-time"]) + 1, fields["filename"], NOTE.findall(note), trailer.strip())
    return lines, commits


def transcripts(checkouts: list[str], commits: dict[str, Commit]) -> tuple[list[Path], list[Path]]:
    """The transcripts of the sessions that ran in one of the repository's checkouts and of the ones the notes name, then
    the ones of the other projects. The oldest comes first: a forked session's transcript starts with a copy of the
    original's entries, and of two equal ones the caller takes the first."""
    names = tuple(re.sub(r"[^A-Za-z0-9]", "-", folder)[:200] + "-" for folder in checkouts)
    own = {path for folder in PROJECTS.glob("*") if f"{folder.name}-".startswith(names)
           for path in folder.rglob("*.jsonl")}
    for session in {session for commit in commits.values() for session, _ in commit.authors}:
        own.update(path for main in PROJECTS.glob(f"*/{session}.jsonl") for path in session_transcripts(str(main)))
    paths = sorted(PROJECTS.rglob("*.jsonl"), key=lambda path: (getattr(path.stat(), "st_birthtime", 0), path))
    return [path for path in paths if path in own], [path for path in paths if path not in own]


def is_same_file(path: str, file: str, checkouts: list[str], is_own: bool) -> bool:
    """Whether `path` is the repository's `file` in one of its `checkouts`. A folder that is gone may have been a worktree
    or a copy the agent worked on: a session that ran in the repository proves it, or the folder's place in a checkout."""
    if not path.endswith("/" + file):
        return False
    folder = path[:-len(file) - 1]
    found = checkout(folder)
    return str(found) in checkouts and found == Path(folder).resolve() if found else (
        is_own or folder.startswith(tuple(f"{root}/" for root in checkouts)))


def works_in(call: Call, checkouts: list[str]) -> bool:
    """Whether the shell command can write in one of the repository's `checkouts`."""
    return not {str(root) for root in call.checkouts}.isdisjoint(checkouts)


def names_file(command: str, file: str) -> bool:
    """Whether the shell command names the repository's `file`, by its path or by the end of it."""
    words = re.findall(rf"""[^\s"'`=;|&<>(),:]*{re.escape(Path(file).name)}(?![\w-])""", command)
    return any(word.endswith("/" + file) or f"/{file}".endswith("/" + re.sub(r"^(\.\.?/)+", "", word)) for word in words)


def plain_lines(text: object) -> list[str]:
    """The lines without indentation and without backslashes: a shell command escapes some characters of the text it
    writes."""
    return [line.strip() for line in str(text).replace("\\", "").split("\n")]


def edits(paths: list[Path], files: set[str], checkouts: list[str], is_own: bool) -> list[Edit]:
    """The edits of the file, under each of the names it had, and the shell commands that write and name it."""
    found = []
    for transcript in paths:
        tool_uses, results = {}, {}
        for entry in entries_with(transcript, {Path(file).name for file in files}):
            tool_uses.update((tool_use.get("id"), (Call(entry, tool_use), tool_use["input"]))
                             for tool_use in calls_in(entry))
            results.update(recorded(entry))
        for call_id, (call, details) in tool_uses.items():
            if call.file and any(is_same_file(call.file, file, checkouts, is_own) for file in files):
                changes = [results[call_id]] if call_id in results else [
                    given(change) for change in details.get("edits") or [details] if isinstance(change, dict)]
                found += [Edit(call.start, transcript, *change) for change in changes]
            elif call.is_writing and any(names_file(call.command, file) for file in files) and (
                    is_own or works_in(call, checkouts)):
                found.append(Edit(call.start, transcript, "\n".join(plain_lines(call.command)), set(), set(), False))
    return found


def recorded(entry: dict) -> dict[str, tuple[str, set[str], set[str], bool]]:
    """The last four fields of an edit from the patch Claude Code records in its result, by the call's id. A subagent's
    transcript has none."""
    details = entry.get("toolUseResult")
    try:
        lines = [line for hunk in details["structuredPatch"] for line in hunk["lines"]]
        call_id = entry["message"]["content"][0]["tool_use_id"]
    except (KeyError, TypeError, IndexError):
        return {}
    if details.get("type") == "create":
        lines = [f"+{line}" for line in str(details.get("content")).split("\n")]
    unchanged_or_added, added, removed = (plain_lines("\n".join(line[1:] for line in lines if line[:1] in marks))
                                          for marks in (" +", "+", "-"))
    return {call_id: ("\n".join(unchanged_or_added), set(Counter(added) - Counter(removed)), {*added} & {*removed}, True)}


def given(change: dict) -> tuple[str, set[str], set[str], bool]:
    """The last four fields of an edit from the text the agent gave."""
    if "content" in change:
        file_lines = plain_lines(change["content"])
        return "\n".join(file_lines), set(file_lines), set(), False
    old_lines, new_lines = plain_lines(change.get("old_string")), plain_lines(change.get("new_string"))
    added = set(Counter(new_lines) - Counter(old_lines))
    return "\n".join(new_lines), added, added & {new_lines[0], new_lines[-1]}, True


def main_transcript(transcript: Path) -> Path:
    """The session's own transcript: a subagent's is under `<session>/subagents/`, beside `<session>.jsonl`."""
    folders = [parent for parent in transcript.parents if parent.name == "subagents"]
    return folders[-1].parent.with_suffix(".jsonl") if folders else transcript


def writing_edit(lines: list[Line], index: int, commit: Commit, candidates: list[Edit]) -> Edit | None:
    """The one of the `candidates` that wrote the line at `index` before its commit. An edit that wrote the line since the
    file's previous commit comes before an older one, because that commit took in the older one's lines. The same line may
    be in several places, so of equal matches first comes the one that also holds the lines beside it, then one by the
    agent or the session in the commit's note, then the last. Of the texts that only hold the line it is the first, since
    a later one may have found it there."""
    text, surrounding_lines = lines[index].text, lines[max(index - 1, 0):index + 2]
    beside = [(above, below) for above, below in zip(surrounding_lines, surrounding_lines[1:]) if above.text and below.text]
    pairs = [f"{above.text}\n{below.text}" for above, below in beside]
    worded_pairs = [pair for pair in pairs if re.search(r"\w.*\n.*\w", pair)]
    is_beside_its_own = any(above.commit == below.commit for above, below in beside)

    def match(edit: Edit) -> int:
        """3 when the edit added the line, 2 when its text holds it, 1 when it moved the line or added part of it. In an
        edit older than the file's previous commit, a bracket beside a short line proves nothing."""
        proofs = pairs if edit.at >= commit.previous_at else worded_pairs
        is_distinct = len(text) >= MIN_DISTINCT_CHARS or any(pair in edit.text for pair in proofs)
        if text in edit.lines and (is_distinct or not is_beside_its_own):
            return 3 if edit.is_compared else 2
        if is_distinct and not edit.is_compared and text in edit.text:
            return 2
        return int(any(len(part) >= MIN_DISTINCT_CHARS and part in text for part in edit.parts))

    def evidence(edit: Edit) -> tuple:
        session, agent = main_transcript(edit.transcript).stem, edit.transcript.stem.partition("agent-")[2]
        return (match(edit) > 1 and edit.at >= commit.previous_at, match(edit), sum(pair in edit.text for pair in pairs),
                (session, agent) in commit.authors, session in dict(commit.authors),
                edit.at if edit.is_compared else -edit.at)

    return max((edit for edit in candidates if edit.at <= commit.committed_at and match(edit)), key=evidence,
               default=None)


def writing_edits(lines: list[Line], commits: dict[str, Commit], candidates: list[Edit]) -> list[Edit | None]:
    """The edit that wrote each line. A line without a word, such as a bracket, goes with the line beside it."""
    lines = [Line(line.commit, *plain_lines(line.text)) for line in lines]
    found = [writing_edit(lines, index, commits[line.commit], candidates) if re.search(r"\w", line.text) else None
             for index, line in enumerate(lines)]
    for indexes, step in ((range(1, len(lines)), 1), (range(len(lines) - 2, -1, -1), -1)):
        for index in indexes:
            if not re.search(r"\w", lines[index].text) and lines[index - step].commit == lines[index].commit:
                found[index] = found[index] or found[index - step]
    return found


def request_text(typed: str) -> str:
    """The user's words in a typed message, on one line. A command of Claude Code asks for work only with a text, as in
    `/goal The tests pass`: `/model opus` gives ""."""
    command = COMMAND.match(typed)
    if command:
        opening_message, name, text = command.groups(default="")
        return " ".join([name, *text.split()]) if opening_message or len(text.split()) > 1 else ""
    words = ADDED_NOTE.sub(" ", own_words(typed)).strip() or " ".join(PASTED.findall(typed))
    return " ".join(words.split())


@lru_cache(maxsize=None)
def session_details(transcript: Path) -> tuple[str, list[tuple[float, str]]]:
    """The name of the session and the user's requests, each with its time, from the session's own transcript."""
    name_by_kind, requests = {}, []
    for line in lines_of(transcript):
        if b'"tool_use_id"' in line or not any(mark in line for mark in NAME_OR_MESSAGE):
            continue
        entry = parsed(line)
        try:
            if entry.get("type") in ("custom-title", "ai-title"):
                name_by_kind[entry["type"]] = entry.get("customTitle") or entry.get("aiTitle")
                continue
            typed = typed_text(entry["message"]["content"]) if is_typed_entry(entry) else queued_prompt(entry)
        except (KeyError, TypeError, AttributeError):
            continue
        request = request_text(typed or "")
        if request:
            requests.append((seconds(entry.get("timestamp")), request))
    return name_by_kind.get("custom-title") or name_by_kind.get("ai-title") or transcript.stem, requests


@lru_cache(maxsize=None)
def started_at(transcript: Path) -> float:
    """The time of the transcript's first entry that has one, or 0."""
    try:
        with transcript.open("rb") as lines:
            return next(filter(None, (seconds(parsed(line).get("timestamp")) for line in lines)), 0.0)
    except OSError:
        return 0.0


@lru_cache(maxsize=None)
def agent_name(transcript: Path) -> str:
    """The task and the type of a subagent, from the file Claude Code keeps beside its transcript."""
    try:
        details = parsed(transcript.with_suffix(".meta.json").read_bytes())
        return f"{details['description']} ({details['agentType']})"
    except (OSError, KeyError):
        return transcript.stem


def origin(sha: str, transcript: Path, at: float) -> Origin:
    """The session at work in the transcript and the last request the user typed before `at`; for a subagent, before it
    started."""
    session = main_transcript(transcript)
    is_subagent = transcript != session
    name, requests = session_details(session)
    asked = [words for moment, words in requests if moment <= (started_at(transcript) if is_subagent else at)]
    shown = asked[-1:]
    if shown and len(shown[0]) < MIN_REQUEST_CHARS:
        shown = [words for words in asked[:-1] if len(words) >= MIN_REQUEST_CHARS][-1:] + shown
    return Origin(sha, name, agent_name(transcript) if is_subagent else "", "\n".join(map(shortened, shown)),
                  f"claude --resume {session.stem}")


def gives_title(command: str, title: str) -> bool:
    """Whether the shell command holds the whole title: on a line or in quotes of its own, or as the word after `-m`."""
    words = r"\s+".join(map(re.escape, title.replace("\\", "").split()))
    return bool(re.search(
        rf"""["'\n]\s*{words}\s*(?:["'\n]|$)|(?:-\w*m|--message)[\s=]*{words}(?:[\s;&|)]|$)""", command))


def commits_in(call: Call, title: str, checkouts: list[str]) -> bool:
    """Whether the `git commit` command can work in one of the repository's `checkouts`, or in a folder that is gone, such
    as a removed worktree or the repository's older place. For a gone folder a short title proves nothing."""
    return works_in(call, checkouts) or (
        len(title) >= MIN_DISTINCT_CHARS and not all(map(os.path.isdir, folders_of(call.command, call.folder))))


def committer(sha: str, commit: Commit, own: list[Path], others: list[Path], checkouts: list[str]) -> Origin:
    """The session that made the commit: from its note, its cloud session, or the command that gives its title."""
    paths = own + others
    if commit.authors:
        session, agent = commit.authors[0]
        calls = [(commit.committed_at, path) for path in paths if path.stem == (f"agent-{agent}" if agent else session)]
        if not calls:
            return Origin(sha, f"{session} (its transcript is gone)")
    elif commit.cloud_session:
        session = commit.cloud_session.split("\n")[0]
        return Origin(sha, session, reopen=f"claude --teleport {session.rsplit('/', 1)[-1]}")
    else:
        # The longest run of characters that JSON writes as they are.
        words = max(re.findall(r"[\w ,.:;()-]+", commit.title), key=len, default=commit.title)
        open_then = [path for path in paths if is_committed(sha)
                     and started_at(path) <= commit.committed_at and commit.authored_at <= path.stat().st_mtime]
        calls = [(call.start, path) for path in open_then for entry in entries_with(path, {words})
                 for call in (Call(entry, tool_use) for tool_use in calls_in(entry))
                 if commit.authored_at - MAX_COMMAND_SECONDS <= call.start <= commit.committed_at
                 and COMMITTING.search(call.command) and gives_title(call.command, commit.title)
                 and (path in own or commits_in(call, commit.title, checkouts))]
        if not calls:
            return Origin(sha, "none found on this computer: written by hand or on another computer, "
                               "or its transcript is gone")
    at, transcript = min(calls, key=lambda call: abs(call[0] - commit.authored_at))
    found = origin(sha, transcript, at)
    return found._replace(session=f"{found.session} (made the commit; the edit was not found)")


def ranges(numbers: list[int]) -> str:
    """`lines 3-5, 9` for the lines 3, 4, 5 and 9."""
    found = []
    for number in numbers:
        if found and number == found[-1][1] + 1:
            found[-1][1] = number
        else:
            found.append([number, number])
    listed = ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in found)
    return f"line {listed}" if len(numbers) == 1 else f"lines {listed}"


def origins(root: Path, lines: list[Line], commits: dict[str, Commit], numbers: list[int]) -> dict[Origin, list[int]]:
    """The numbers of the lines that share each origin, in the order of the file."""
    checkouts = re.findall(r"^worktree (.+)$", git(root, "worktree", "list", "--porcelain") or "", re.M) + [str(root)]
    own, others = transcripts(checkouts, commits)
    files = {commit.file for commit in commits.values()}
    candidates, edit_by_index = [], [None] * len(lines)
    for paths in (own, others):
        last_commit_at = max((commits[lines[number - 1].commit].committed_at for number in numbers
                              if not edit_by_index[number - 1]), default=0)
        candidates += edits([path for path in paths if started_at(path) <= last_commit_at], files, checkouts, paths is own)
        edit_by_index = writing_edits(lines, commits, candidates)
    committer_by_sha, numbers_by_origin = {}, defaultdict(list)
    for number in numbers:
        sha, edit = lines[number - 1].commit, edit_by_index[number - 1]
        if not edit and sha not in committer_by_sha:
            committer_by_sha[sha] = committer(sha, commits[sha], own, others, checkouts)
        numbers_by_origin[origin(sha, edit.transcript, edit.at) if edit else committer_by_sha[sha]].append(number)
    return numbers_by_origin


def paragraph(heading: str, line_origin: Origin, commit: Commit) -> str:
    """One entry of the answer: the lines, then where they come from."""
    sha, session, agent, request, reopen = line_origin
    date = datetime.fromtimestamp(commit.authored_at).strftime("%Y-%m-%d")
    fields = {"commit": f"{sha[:7]} {date} {commit.title}" if is_committed(sha) else "none yet",
              "session": session, "agent": agent, "request": request, "reopen": reopen}
    return "\n".join([heading, *(f"  {name:<9}{text}".replace("\n", "\n" + " " * 11)
                                 for name, text in fields.items() if text)])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine blame", description=(
        "Print the commit, the Claude Code session and the request behind a line of code, or behind each part of a "
        "file."))
    parser.add_argument("target", metavar="FILE[:LINE]")
    target = parser.parse_args(argv).target
    file, _, wanted = target.rpartition(":")
    if Path(target).is_file() or not wanted.isdigit():
        file, wanted = target, ""
    path = Path(file).resolve()
    if not path.is_file():
        parser.error(f"no file {file}")
    root = checkout(str(path.parent))
    if root is None:
        parser.error(f"{file} is outside a git repository")
    lines, commits = blamed(root, str(path.relative_to(root)))
    if not 1 <= int(wanted or 1) <= len(lines):
        parser.error(f"{file} has {len(lines)} lines")
    line = f": {shortened(lines[int(wanted) - 1].text)}" if wanted else ""
    numbers_by_origin = origins(root, lines, commits, [int(wanted)] if wanted else [*range(1, len(lines) + 1)])
    print("\n\n".join(paragraph(ranges(numbers) + line, line_origin, commits[line_origin.commit])
                      for line_origin, numbers in numbers_by_origin.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
