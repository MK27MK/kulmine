#!/usr/bin/env python3
"""`kulmine blame FILE[:LINE]`: from a line of code to the Claude Code session that wrote it and the request behind it.

`git blame` names the commit of a line, but the session that commits may only collect the work of another session or of a
subagent. So the author is the last edit of the file, before that commit, that added the line: an `Edit` or a `Write`, or
a shell command that names the file and holds the line. The edits come from the transcripts Claude Code keeps on this
computer, of the sessions that ran in the repository and of the ones the commits' notes name (`note_commits.py`).

A line no edit explains leads to the session that made its commit: the one in the note, the cloud session in the commit's
`Claude-Session` line, or the one whose `git commit` command gives the title. The rest was written by hand, or its
transcript is gone: Claude Code deletes them after `cleanupPeriodDays`.

The transcripts' format is internal to Claude Code and changes between versions, so an entry this script cannot read is
skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterator, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from note_commits import REF, gives_title  # noqa: E402
from repository import checkout, commit_moment, common_folder, git  # noqa: E402
from transcript import (is_typed_entry, named_files, queued_prompt, session_transcripts, typed_text,  # noqa: E402
                        written_at)

PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
BLAMED = re.compile(r"([0-9a-f]{40,64}) \d+ \d+")
NOTE = re.compile(r"Session: (\S+)(?:\nAgent: (\S+))?")
# Shorter text, such as `return None`, is in many places by chance: alone it proves nothing.
MIN_DISTINCT_CHARS = 20
# Words that mark the transcript lines with the session's name or a typed message, to parse no other.
NAME_OR_MESSAGE = (b'"user"', b'"queued_command"', b'"custom-title"', b'"ai-title"')
# Text in a typed message that the user did not write: `<system-reminder>`, `<bash-input>`, `<!-- reply 3 -->`.
INJECTED = re.compile(
    r"<(\w+[-_][\w-]+|attachment)\b[^>]*>.*?</\1\b[^>]*>|<!--.*?-->|\[Request interrupted[^\]]*\]", re.S)
PASTED = re.compile(r"<pasted_content\b[^>]*>(.*?)</pasted_content", re.S)
# A slash command as typed. A skill's entry opens with its message, one of Claude Code's own commands with its name.
COMMAND = re.compile(r"\s*(<command-message>.*?</command-message>\s*)?<command-name>(.*?)</command-name>"
                     r"(?:\s*<command-message>.*?</command-message>)?(?:\s*<command-args>(.*?)</command-args>)?", re.S)
MAX_SHOWN_CHARS = 160
# A shorter request, such as "yes, go ahead", is shown with the last longer one before it.
MIN_REQUEST_CHARS = 30


class Line(NamedTuple):
    commit: str
    text: str


class Commit(NamedTuple):
    title: str
    authored_at: int
    committed_at: float
    file: str  # the blamed file's path in this commit
    authors: list[tuple[str, str]]  # the session and agent of each paragraph in its note
    cloud_session: str


class Edit(NamedTuple):
    at: float
    transcript: Path
    is_shell: bool
    text: str  # the new text or the whole shell command, without indentation
    added: set[str]  # the new lines the old text lacked; none for a shell command, which may hold them inside a string
    parts: set[str]  # the first and the last of them, which may be only some words of a line of the file


class Origin(NamedTuple):
    """What the lines of one entry of the answer share."""
    commit: str
    session: str
    agent: str = ""
    request: str = ""
    reopen: str = ""


def is_committed(sha: str) -> bool:
    """Whether `sha` names a commit: git gives a line not committed yet a hash of zeros."""
    return bool(sha.strip("0"))


def blamed(root: Path, file: str) -> tuple[list[Line], dict[str, Commit]]:
    """The lines of the file, and their commits by hash."""
    porcelain = git(root, "-c", "core.quotePath=false", "blame", "--porcelain", "--", file)
    if porcelain is None:
        if git(root, "cat-file", "-e", f"HEAD:{file}") is not None:
            sys.exit(f"kulmine blame: `git blame` fails on {file}")
        with (root / file).open(encoding="utf-8", errors="replace") as text:
            return [Line("0", line.strip()) for line in text], {"0": Commit("", 0, sys.maxsize, file, [], "")}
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
    committed = [*filter(is_committed, fields_by_sha)]
    logged = git(root, "log", "--no-walk", "--no-show-signature", f"--notes={REF}",
                 "--format=%x1e%H%x1f%N%x1f%(trailers:key=Claude-Session,valueonly)", *committed) if committed else None
    marks_by_sha = {sha: marks for sha, *marks in (record.split("\x1f") for record in (logged or "").split("\x1e")[1:])}
    commits = {}
    for sha, fields in fields_by_sha.items():
        note, trailer = marks_by_sha.get(sha, ("", ""))
        commits[sha] = Commit(fields["summary"], int(fields["author-time"]),
                              commit_moment(root, sha, int(fields["committer-time"])), fields["filename"],
                              NOTE.findall(note), trailer.strip())
    return lines, commits


def transcripts(root: Path, commits: dict[str, Commit]) -> list[Path]:
    """The transcripts of the sessions that ran in a checkout of the repository, and of the ones the notes name. The
    oldest comes first: a forked session's transcript starts with a copy of the original's entries, and of two equal
    ones the caller takes the first."""
    checkouts = re.findall(r"^worktree (.+)$", git(root, "worktree", "list", "--porcelain") or "", re.M)
    names = tuple(re.sub(r"[^A-Za-z0-9]", "-", folder)[:200] + "-" for folder in [str(root), *checkouts])
    found = {path for folder in PROJECTS.glob("*") if f"{folder.name}-".startswith(names)
             for path in folder.rglob("*.jsonl")}
    for session in {session for commit in commits.values() for session, _ in commit.authors}:
        found.update(path for main in PROJECTS.glob(f"*/{session}.jsonl") for path in session_transcripts(str(main)))
    return sorted(found, key=lambda path: (getattr(path.stat(), "st_birthtime", 0), path))


def tool_calls(transcript: Path, needles: set[str]) -> Iterator[tuple[float, dict]]:
    """The time and content of each tool call on a line of the transcript that holds one of `needles`."""
    try:
        text = transcript.read_bytes()
    except OSError:
        return
    for needle in needles:
        encoded, position = json.dumps(needle, ensure_ascii=False)[1:-1].encode(), 0
        while (position := text.find(encoded, position)) >= 0:
            start, end = text.rfind(b"\n", 0, position) + 1, text.find(b"\n", position)
            position = end if end >= 0 else len(text)
            if b'"tool_use"' not in text[start:position]:
                continue
            try:
                entry = json.loads(text[start:position])
                # Only an `assistant` entry is a call: the record of a request repeats earlier ones.
                blocks = entry["message"]["content"] if entry["type"] == "assistant" else []
                calls = [block for block in blocks if block["type"] == "tool_use" and isinstance(block["input"], dict)]
            except (ValueError, KeyError, TypeError):
                continue
            yield from ((written_at(entry), call) for call in calls)


def is_same_file(root: Path, path: str, file: str) -> bool:
    """Whether `path` is the repository's `file` in one of its checkouts, or in a folder outside any repository: a
    worktree since removed, or a copy the agent worked on."""
    if not path.endswith("/" + file):
        return False
    folder = path[:-len(file) - 1]
    found = checkout(folder)
    return found is None or (found == Path(folder).resolve() and common_folder(found) == common_folder(root))


def stripped_lines(text: object) -> list[str]:
    return [line.strip() for line in str(text).split("\n")]


def new_text(change: dict) -> tuple[str, set[str], set[str]]:
    """The `text`, `added` and `parts` of an `Edit`."""
    old_lines = stripped_lines(change.get("old_string", ""))
    new_lines = stripped_lines(change.get("new_string", change.get("content", "")))
    added = set(Counter(new_lines) - Counter(old_lines))
    return "\n".join(new_lines), added, {line for line in added & {new_lines[0], new_lines[-1]}
                                         if len(line) >= MIN_DISTINCT_CHARS}


def edits(root: Path, files: set[str], paths: list[Path]) -> list[Edit]:
    """The edits of the file, under each of the names it had, and the shell commands that name it."""
    names = {"/".join(Path(file).parts[start:]) for file in files for start in range(len(Path(file).parts))}
    found = []
    for transcript in paths:
        for at, call in tool_calls(transcript, {Path(file).name for file in files}):
            details = call["input"]
            if call.get("name") == "Bash":
                command = str(details.get("command", ""))
                if any(name in names or is_same_file(root, name, file)
                       for name in named_files(command) for file in files):
                    found.append(Edit(at, transcript, True, "\n".join(stripped_lines(command)), set(), set()))
            elif any(is_same_file(root, str(details.get("file_path", "")), file) for file in files):
                found.extend(Edit(at, transcript, False, *new_text(change))
                             for change in details.get("edits") or [details] if isinstance(change, dict))
    return found


def main_transcript(transcript: Path) -> Path:
    """The session's own transcript: a subagent's is under `<session>/subagents/`, beside `<session>.jsonl`."""
    folders = [parent for parent in transcript.parents if parent.name == "subagents"]
    return folders[-1].parent.with_suffix(".jsonl") if folders else transcript


def writing_edit(lines: list[Line], index: int, commit: Commit, candidates: list[Edit]) -> Edit | None:
    """The one of the `candidates` that wrote the line at `index` before its commit. The same line may be in several
    places, so first comes the one that also wrote the lines beside it, then the one that holds more of the line, then
    one by the agent or the session in the commit's note, then the last."""
    text, around = lines[index].text, lines[max(index - 1, 0):index + 2]
    pairs = [f"{first.text}\n{second.text}" for first, second in zip(around, around[1:]) if first.text and second.text]

    def match(edit: Edit) -> int:
        """3 when the edit added the line, 2 when it is a shell command that holds it, 1 when it added part of it."""
        if edit.is_shell:
            is_proof = len(text) >= MIN_DISTINCT_CHARS or any(pair in edit.text for pair in pairs)
            return 2 if text in edit.text and is_proof else 0
        return 3 if text in edit.added else int(any(part in text for part in edit.parts))

    def evidence(edit: Edit) -> tuple:
        session, agent = main_transcript(edit.transcript).stem, edit.transcript.stem.partition("agent-")[2]
        return (sum(pair in edit.text for pair in pairs), match(edit), (session, agent) in commit.authors,
                session in dict(commit.authors), edit.at)

    return max((edit for edit in candidates if edit.at <= commit.committed_at and match(edit)), key=evidence,
               default=None)


def writing_edits(lines: list[Line], commits: dict[str, Commit], candidates: list[Edit]) -> list[Edit | None]:
    """The edit that wrote each line. A line without a word, such as a bracket, goes with the line beside it."""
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
    words = INJECTED.sub(" ", typed).strip() or " ".join(PASTED.findall(typed))
    return " ".join(words.split())


@lru_cache(maxsize=None)
def session_details(transcript: Path) -> tuple[str, list[tuple[float, str]]]:
    """The name of the session and the user's requests, each with its time, from the session's own transcript."""
    name_by_kind, requests = {}, []
    try:
        lines = transcript.read_bytes().split(b"\n")
    except OSError:
        lines = []
    for line in lines:
        if b'"tool_use_id"' in line or not any(mark in line for mark in NAME_OR_MESSAGE):
            continue
        try:
            entry = json.loads(line)
            if entry.get("type") in ("custom-title", "ai-title"):
                name_by_kind[entry["type"]] = entry.get("customTitle") or entry.get("aiTitle")
                continue
            typed = typed_text(entry["message"]["content"]) if is_typed_entry(entry) else queued_prompt(entry)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        request = request_text(typed or "")
        if request:
            requests.append((written_at(entry), request))
    return name_by_kind.get("custom-title") or name_by_kind.get("ai-title") or transcript.stem, requests


@lru_cache(maxsize=None)
def started_at(transcript: Path) -> float:
    """The time of the transcript's first entry that has one, or 0."""
    try:
        with transcript.open(encoding="utf-8") as entries:
            return next(filter(None, (written_at(json.loads(entry)) for entry in entries)), 0.0)
    except (OSError, ValueError, AttributeError):
        return 0.0


@lru_cache(maxsize=None)
def agent_name(transcript: Path) -> str:
    """The task and the type of a subagent, from the file Claude Code keeps beside its transcript."""
    try:
        details = json.loads(transcript.with_suffix(".meta.json").read_text(encoding="utf-8"))
        return f"{details['description']} ({details['agentType']})"
    except (OSError, ValueError, KeyError, TypeError):
        return transcript.stem


def shortened(words: str) -> str:
    return words if len(words) <= MAX_SHOWN_CHARS else words[:MAX_SHOWN_CHARS].rsplit(" ", 1)[0] + "…"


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


def committer(sha: str, commit: Commit, paths: list[Path]) -> Origin:
    """The session that made the commit: from its note, its cloud session, or the command that gives its title."""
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
        calls = [(at, path) for path in paths if is_committed(sha) and started_at(path) <= commit.authored_at
                 and path.stat().st_mtime >= commit.authored_at for at, call in tool_calls(path, {words})
                 if at <= commit.committed_at and gives_title(str(call["input"].get("command", "")), commit.title)]
        if not calls:
            return Origin(sha, "none found on this computer: written by hand, or its transcript is gone")
    at, transcript = max(calls, key=lambda call: call[0])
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
    last_commit_at = max(commits[lines[number - 1].commit].committed_at for number in numbers)
    paths = [path for path in transcripts(root, commits) if started_at(path) <= last_commit_at]
    edit_by_index = writing_edits(lines, commits, edits(root, {commit.file for commit in commits.values()}, paths))
    committer_by_sha, numbers_by_origin = {}, defaultdict(list)
    for number in numbers:
        sha, edit = lines[number - 1].commit, edit_by_index[number - 1]
        if not edit and sha not in committer_by_sha:
            committer_by_sha[sha] = committer(sha, commits[sha], paths)
        numbers_by_origin[origin(sha, edit.transcript, edit.at) if edit else committer_by_sha[sha]].append(number)
    return numbers_by_origin


def paragraph(heading: str, found: Origin, commit: Commit) -> str:
    """One entry of the answer: the lines, then where they come from."""
    date = datetime.fromtimestamp(commit.authored_at).strftime("%Y-%m-%d")
    fields = {"commit": f"{found.commit[:7]} {date} {commit.title}" if is_committed(found.commit) else "none yet",
              "session": found.session, "agent": found.agent, "request": found.request, "reopen": found.reopen}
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
    print("\n\n".join(paragraph(ranges(numbers) + line, found, commits[found.commit])
                      for found, numbers in numbers_by_origin.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
