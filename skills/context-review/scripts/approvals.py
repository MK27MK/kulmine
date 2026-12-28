#!/usr/bin/env python3
"""The review status of a project's markdown files and glossary: which parts of them a person has approved.

The files under review are every markdown file git tracks or would track (untracked files that `.gitignore` does not
exclude), outside `vendor/`, `node_modules/` and `.kulmine/`. They have two sides: the harness files, which instruct the
agent (`hooks/instructions/harness_files.py`) and which the user manages on the Architecture screen, and the project
context, all the others, on the Context screen. Each file is split into sections, one per heading, plus the text before
the first heading; a section's key is the path of headings that leads to it, such as `Rules › Before committing`. The
root `GLOSSARY.md` is reviewed term by term by `skills/domain-modeling/scripts/glossary.py` instead.

An approval holds the exact text the person approved, so a section the agent changes afterwards shows as changed, with
the approved text beside it, until the person approves it again. Approvals and comments live in
`.kulmine/approvals.json`, committed with the project so every clone and cloud session sees them. The older glossary
state files, `.glossary.json` and `.kulmine/glossary.json`, are read into it once and removed at the next write.

A comment is `{id, path, key, by, text, at, resolved}`, with `quote` and `nth` when it stands on a passage of its section
(the passage's words, and how many times the section holds them before it) and `answers`, the id of the comment that opened
its thread, when it answers one. A comment on a term has `term` in place of `path` and `key`.

Status of a section: `approved` (its text is the approved text), `changed` (approved once, the text differs since),
`new` (never approved). Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import uuid
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

import disabled

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hooks" / "instructions"))
import harness_files  # noqa: E402

STORE = Path(".kulmine") / "approvals.json"
OLD_GLOSSARY_STATES = (Path(".glossary.json"), Path(".kulmine") / "glossary.json")
GLOSSARY = "GLOSSARY.md"
EXCLUDED_DIRS = {"vendor", "node_modules", ".kulmine"}
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^[ \t]*(```|~~~)")
SEPARATOR = " › "
TOP = "(top of the file)"
# The words the screen shows for the text before the first heading.
SHOWN_TOP = "Top of the file"
# The most matches a search answers with.
N_OF_SHOWN_MATCHES = 60


@dataclass
class Section:
    key: str
    heading: str
    line: int
    text: str


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normal(text: str) -> str:
    """The text with trailing spaces and blank lines at either end dropped, so they never count as a change."""
    return "\n".join(line.rstrip() for line in text.strip("\n").splitlines()).strip()


def sections(source: str) -> list[Section]:
    """The file split at every heading outside a code block; the text before the first heading when it has any."""
    lines = source.split("\n")
    starts: list[tuple[int, int, str]] = []
    fence = None
    for number, line in enumerate(lines):
        opening = FENCE.match(line)
        if opening:
            fence = None if fence == opening[1] else (fence or opening[1])
            continue
        heading = None if fence else HEADING.match(line)
        if heading:
            starts.append((number, len(heading[1]), heading[2]))
    found: list[Section] = []
    first = starts[0][0] if starts else len(lines)
    if normal("\n".join(lines[:first])):
        found.append(Section(TOP, TOP, 1, normal("\n".join(lines[:first]))))
    trail: list[tuple[int, str]] = []
    seen: dict[str, int] = {}
    for index, (number, level, title) in enumerate(starts):
        trail = [(lvl, name) for lvl, name in trail if lvl < level] + [(level, title)]
        key = SEPARATOR.join(name for _, name in trail)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = f"{key} ({seen[key]})"
        end = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
        found.append(Section(key, title, number + 1, normal("\n".join(lines[number:end]))))
    return found


def section_lines(source: str) -> list[list[tuple[int, str]]]:
    """For each section of `sections(source)`, in the same order, the lines the page shows under its heading: each
    line's number in the file and its text without trailing spaces, the blank lines at either end left out."""
    found_sections = sections(source)
    lines = source.split("\n")
    bodies = []
    for index, section in enumerate(found_sections):
        first = 1 if section.key == TOP else section.line + 1
        end = found_sections[index + 1].line if index + 1 < len(found_sections) else len(lines) + 1
        body = [(number, lines[number - 1].rstrip()) for number in range(first, end)]
        while body and not body[0][1]:
            body.pop(0)
        while body and not body[-1][1]:
            body.pop()
        bodies.append(body)
    return bodies


def git_root(start: Path) -> Path:
    try:
        top = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True, timeout=20).stdout.strip()
        return Path(top).resolve()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return start.resolve()


def is_context(path: str) -> bool:
    parts = Path(path).parts
    return (path.endswith(".md") and bool(parts) and not any(part in EXCLUDED_DIRS for part in parts[:-1])
            and path != GLOSSARY)


def context_files(root: Path, is_harness: bool | None = None) -> list[str]:
    """The markdown files under review, relative to the project's root, the root GLOSSARY.md left out: all of them, or with
    `is_harness` only the harness files (true) or only the project context (false)."""
    try:
        listed = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "--", "*.md"],
                                capture_output=True, text=True, check=True, timeout=20).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    return sorted({path for path in listed.splitlines() if is_context(path) and (root / path).is_file()
                   and is_harness in (None, harness_files.is_harness_path(path))})


def glossary_parser() -> ModuleType:
    """The glossary's module, imported late because it imports this one."""
    folder = str(Path(__file__).resolve().parents[2] / "domain-modeling" / "scripts")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import glossary
    return glossary


def text_by_key(root: Path, path: str) -> dict[str, str]:
    """The text of each section of `path`, by its key; for the root GLOSSARY.md, the definition of each term."""
    try:
        source = (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    if path != GLOSSARY:
        return {section.key: section.text for section in sections(source)}
    glossary = glossary_parser()
    return {term.name: term.definition for term in glossary.terms(glossary.parse(source))}


def relative(root: Path, file_path: str) -> str | None:
    """`file_path` relative to `root`, when it is inside it; None otherwise."""
    try:
        return Path(os.path.realpath(file_path)).relative_to(os.path.realpath(root)).as_posix()
    except ValueError:
        return None


def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(handle, "w", encoding="utf-8", newline="") as file:
        file.write(text)
    umask = os.umask(0)
    os.umask(umask)
    os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o666 & ~umask)
    os.replace(temporary, path)


class Invalid(Exception):
    pass


class Conflict(Exception):
    pass


class LostPlace(Conflict):
    """A disabled part's place in its file is gone: the person picks a line for it."""


# ---------------------------------------------------------------------------------------------------------------------
# Comments, on sections and on terms: `comments` is the list of either in the state.

def find_comment(comments: list[dict], comment_id: str | None) -> dict:
    comment = next((comment for comment in comments if comment["id"] == comment_id), None)
    if comment is None:
        raise Invalid("This comment no longer exists.")
    return comment


def add_comment(comments: list[dict], place: dict, body: dict, by: str) -> dict:
    """Add the comment of `body` on `place`: the `path` and the `key` of a section, or a `term`."""
    text, quote = (body.get("text") or "").strip(), (body.get("quote") or "").strip()
    if not text:
        raise Invalid("Write a comment.")
    comment = {"id": uuid.uuid4().hex[:8], **place, "by": by, "text": text, "at": now(), "resolved": False}
    if quote:
        comment.update(quote=quote, nth=int(body.get("nth") or 0))
    if body.get("answers"):
        comment["answers"] = body["answers"]
    comments.append(comment)
    return comment


def settle_comment(comments: list[dict], body: dict) -> None:
    """Resolve, reopen or delete the comment `id` of `body`. `take_back`, the undo of a sent comment, deletes it until the
    agent answers."""
    comment = find_comment(comments, body.get("id"))
    if body.get("take_back"):
        opener_id, later_comments = comment.get("answers") or comment["id"], comments[comments.index(comment) + 1:]
        if any(later["by"] == "agent" and later.get("answers") == opener_id for later in later_comments):
            raise Conflict(f"The agent has already answered, so your {'reply' if comment.get('answers') else 'comment'} stays.")
        comments.remove(comment)
    elif body.get("delete"):
        comments.remove(comment)
    else:
        comment["resolved"] = bool(body.get("resolved", True))


def restore_comment(comments: list[dict], comment: dict) -> None:
    """Put a deleted comment back, in its place by time: the undo of a delete."""
    if not comment.get("id") or any(other["id"] == comment["id"] for other in comments):
        raise Invalid("This comment is already restored.")
    comments.append(comment)
    comments.sort(key=lambda other: other["at"])


def threads(comments: list[dict], is_every_one: bool = False) -> list[dict]:
    """The open conversations, or every one, each as the comment that opens it with the answers to it in `replies`. A thread
    is closed when each of its comments is resolved. An answer saved without `answers` belongs to the user's comment before
    it on the same part."""
    thread_by_id: dict[str, dict] = {}
    last_by_part: dict[tuple, dict] = {}
    for comment in comments:
        part = (comment.get("path"), comment.get("key"), comment.get("term"))
        thread = thread_by_id.get(comment.get("answers") or "")
        if thread is None and comment["by"] == "agent":
            thread = last_by_part.get(part)
            if thread is None:
                continue
        if thread is None:
            thread_by_id[comment["id"]] = last_by_part[part] = {**comment, "replies": []}
        else:
            thread["replies"].append(comment)
    return [thread for thread in thread_by_id.values()
            if is_every_one or not all(comment["resolved"] for comment in turns(thread))]


def turns(thread: dict) -> list[dict]:
    """The comments of a thread, the opening comment first."""
    return [thread, *thread["replies"]]


def is_waiting(thread: dict) -> bool:
    """Whether a comment of the user in the thread waits for the agent's answer."""
    return any(comment["by"] == "user" and not comment["resolved"] for comment in turns(thread))


def open_threads(comments: list[dict]) -> list[dict]:
    """The threads that wait for the agent: the number the screens show beside a file, a section and a term."""
    return [thread for thread in threads(comments) if is_waiting(thread)]


def answer_thread(comments: list[dict], comment_id: str, text: str) -> dict:
    """Add the agent's answer to the thread that holds a comment, and resolve the user's comments in it."""
    thread = next((thread for thread in threads(comments, is_every_one=True)
                   if any(comment["id"] == comment_id for comment in turns(thread))), None)
    if thread is None:
        raise Invalid("This comment no longer exists.")
    # The section or the term may have changed name since: the thread keeps its own.
    place = {part: thread[part] for part in ("path", "key", "term") if part in thread}
    answer = add_comment(comments, place, {"text": text, "answers": thread["id"]}, by="agent")
    for comment in turns(thread):
        if comment["by"] == "user":
            find_comment(comments, comment["id"])["resolved"] = True
    return answer


class Store:
    """`.kulmine/approvals.json`: `files` maps a path to its approved sections (key to text), `comments` holds the
    comments on sections, `glossary` the glossary's own state (`approved` terms and `comments`)."""

    lock = threading.Lock()

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / STORE

    def read(self) -> dict:
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        state.setdefault("files", {})
        state.setdefault("comments", [])
        if "glossary" not in state:
            state["glossary"] = self.old_glossary_state()
        state["glossary"].setdefault("approved", {})
        state["glossary"].setdefault("comments", [])
        return state

    def old_glossary_state(self) -> dict:
        merged: dict = {"approved": {}, "comments": []}
        for old in OLD_GLOSSARY_STATES:
            try:
                state = json.loads((self.root / old).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            merged["approved"] = {**state.get("approved", {}), **merged["approved"]}
            merged["comments"] += state.get("comments", [])
        return merged

    def write(self, state: dict) -> None:
        atomic(self.path, json.dumps(state, indent=2, ensure_ascii=False) + "\n")
        for old in OLD_GLOSSARY_STATES:
            (self.root / old).unlink(missing_ok=True)

    def version(self) -> str:
        try:
            stat = self.path.stat()
            return f"{stat.st_mtime_ns}:{stat.st_size}"
        except OSError:
            return "-"

    # -----------------------------------------------------------------------------------------------------------------
    # Status

    def file_status(self, path: str, state: dict | None = None) -> list[dict]:
        """Every section of `path` with its status, its text and the number of its threads that wait for the agent. A changed
        one has the approved text too, and in `compared` that text without the parts disabled since: the page shows those at
        their place, and the comparison would show them again as removed."""
        state = state or self.read()
        try:
            source = (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        approved = state["files"].get(path, {})
        n_of_open_threads_by_key = Counter(thread["key"] for thread in open_threads(state["comments"]) if thread["path"] == path)
        found_sections = sections(source)
        placed_parts, _ = disabled.layout(self.root, path, source)
        found = []
        for index, (section, body) in enumerate(zip(found_sections, section_lines(source))):
            before = approved.get(section.key)
            status = "new" if before is None else "approved" if normal(before) == section.text else "changed"
            next_line = found_sections[index + 1].line if index + 1 < len(found_sections) else float("inf")
            first_line = section.line if index else 0
            own_parts = [part for part in placed_parts
                         if first_line <= part.get("after_line", part.get("line", 0)) < next_line]
            found.append({"key": section.key, "heading": section.heading, "line": section.line, "text": section.text,
                          "status": status, "approved": before if status == "changed" else None,
                          "compared": disabled.without_parts(before, self.root, path, {part["id"] for part in own_parts})
                          if status == "changed" else None,
                          "n_of_open_threads": n_of_open_threads_by_key[section.key],
                          "lines": [{"number": number, "text": text} for number, text in body], "disabled": own_parts})
        return found

    def lost_parts(self, path: str) -> list[dict]:
        """The disabled parts of `path` whose place in the file is gone, for the person to place. An empty file has no section
        to show a part in: all its parts are lost."""
        try:
            source = (self.root / path).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        placed_parts, lost_parts = disabled.layout(self.root, path, source)
        return lost_parts if sections(source) else [*placed_parts, *lost_parts]

    def summary(self) -> list[dict]:
        """Every file under review with its side and its count of sections in each status, and the glossary as `GLOSSARY.md`."""
        state = self.read()
        n_of_open_threads_by_path = Counter(thread["path"] for thread in open_threads(state["comments"]))
        files = []
        for path in context_files(self.root):
            counts = {"approved": 0, "changed": 0, "new": 0}
            for section in self.file_status(path, state):
                counts[section["status"]] += 1
            files.append({"path": path, "is_harness": harness_files.is_harness_path(path), **counts,
                          "comments": n_of_open_threads_by_path[path]})
        glossary = self.glossary_counts(state)
        if glossary is not None:
            files.append({"path": GLOSSARY, "is_harness": False, **glossary})
        return files

    def glossary_counts(self, state: dict) -> dict | None:
        if not (self.root / GLOSSARY).is_file():
            return None
        glossary = glossary_parser()
        counts = {"approved": 0, "changed": 0, "new": 0}
        for term in glossary.terms(glossary.parse((self.root / GLOSSARY).read_text(encoding="utf-8"))):
            before = state["glossary"]["approved"].get(term.name)
            counts["new" if before is None else "approved" if glossary.normal(before) == glossary.normal(term.text())
                   else "changed"] += 1
        counts["comments"] = len(open_threads(state["glossary"]["comments"]))
        return counts

    def unreviewed(self, path: str) -> list[dict]:
        """The sections of `path` that are not approved; for the root GLOSSARY.md, its terms that are not."""
        if path == GLOSSARY:
            return self.unreviewed_terms()
        return [s for s in self.file_status(path) if s["status"] != "approved"]

    def unreviewed_terms(self) -> list[dict]:
        state = self.read()
        if self.glossary_counts(state) is None:
            return []
        glossary = glossary_parser()
        found = []
        for term in glossary.terms(glossary.parse((self.root / GLOSSARY).read_text(encoding="utf-8"))):
            before = state["glossary"]["approved"].get(term.name)
            if before is None or glossary.normal(before) != glossary.normal(term.text()):
                found.append({"key": term.name, "heading": term.name, "status": "new" if before is None else "changed",
                              "approved": None if before is None else glossary.render(
                                  before["name"], before["definition"], before["avoid"], before.get("aliases", ""))})
        return found

    def search(self, query: str, is_harness: bool) -> list[dict]:
        """The sections and glossary terms of one side that hold every word of `query`, those with the words in their heading
        first: each with its `path`, its `key`, its `heading` and the line that holds the first word."""
        words = query.casefold().split()
        matches_in_heading, matches_in_text = [], []
        for path, key, heading, section_text in self.searched_parts(is_harness) if words else []:
            if not all(word in f"{key}\n{section_text}".casefold() for word in words):
                continue
            line = next((line.strip() for line in section_text.splitlines() if words[0] in line.casefold()), "")
            is_in_heading = all(word in heading.casefold() for word in words)
            (matches_in_heading if is_in_heading else matches_in_text).append(
                {"path": path, "key": key, "heading": heading, "line": line[:200]})
        return (matches_in_heading + matches_in_text)[:N_OF_SHOWN_MATCHES]

    def searched_parts(self, is_harness: bool) -> Iterator[tuple[str, str, str, str]]:
        """Each section of the harness files, or each glossary term and each section of the project context, as its path, its
        key, its heading and the text under it."""
        if not is_harness and (self.root / GLOSSARY).is_file():
            glossary = glossary_parser()
            for term in glossary.terms(glossary.parse((self.root / GLOSSARY).read_text(encoding="utf-8"))):
                yield GLOSSARY, term.name, term.name, f"{term.definition}\n{term.aliases}\n{term.avoid}"
        for path in context_files(self.root, is_harness):
            for key, text in text_by_key(self.root, path).items():
                yield path, key, key.rsplit(SEPARATOR, 1)[-1], text if key == TOP else text.partition("\n")[2]

    # -----------------------------------------------------------------------------------------------------------------
    # Changes the person made on the screens

    def current(self, path: str, seen_text_by_key: dict[str, str | None]) -> list[Section]:
        """The sections of `path` with these keys as the file holds them now; Conflict if one no longer has the text the page
        saw."""
        if not is_context(path) or path not in context_files(self.root):
            raise Invalid(f"{path} is no longer in the project. Reload the page.")
        section_by_key = {section.key: section for section in sections((self.root / path).read_text(encoding="utf-8"))}
        for key, seen_text in seen_text_by_key.items():
            section = section_by_key.get(key)
            if section is None or (seen_text is not None and normal(seen_text) != section.text):
                raise Conflict(f"“{key}” changed in {path}. Review the new text.")
        return [section_by_key[key] for key in seen_text_by_key]

    def approve(self, body: dict) -> None:
        """Approve the section `key`, or take its approval back, as `approve_file` does with several."""
        key = body.get("key") or ""
        self.approve_file({**body, "sections": {key: body.get("text")}, "before": {key: body.get("before")}})

    def approve_file(self, body: dict) -> None:
        """Approve the `sections` of a file, each key with the text the page saw, as long as none changed since. With `approved`
        false it takes their approvals back, and `before` holds the text approved before each, to compare with again."""
        path, before_by_key = body.get("path") or "", body.get("before") or {}
        with self.lock:
            state = self.read()
            current_sections = self.current(path, body.get("sections") or {})
            approved = state["files"].setdefault(path, {})
            for section in current_sections:
                if body.get("approved", True):
                    approved[section.key] = section.text
                elif before_by_key.get(section.key):
                    approved[section.key] = str(before_by_key[section.key])
                else:
                    approved.pop(section.key, None)
            self.prune(state)
            self.write(state)

    def prune(self, state: dict) -> None:
        """Drop the approvals of files that no longer exist and of sections no longer in their file."""
        files = set(context_files(self.root))
        for path in list(state["files"]):
            if path not in files:
                del state["files"][path]
                continue
            keys = {s.key for s in sections((self.root / path).read_text(encoding="utf-8"))}
            state["files"][path] = {k: v for k, v in state["files"][path].items() if k in keys}

    def disable(self, body: dict) -> dict:
        """Cut a part out of a file under review and keep it in `.kulmine/disabled.json` (`disabled.py`)."""
        path = body.get("path") or ""
        if path not in context_files(self.root):
            raise Invalid(f"{path} is no longer in the project. Reload the page.")
        part = self.keeping_approvals(path, lambda: disabled.disable(
            self.root, path, body.get("start") or {}, body.get("end") or {}, body.get("text") or "", atomic))
        return {"id": part["id"]}

    def enable(self, body: dict) -> dict:
        """Put a disabled part back in its file: at its place, or after the line `after_line` the person picked."""
        path = body.get("path") or ""
        after_line = body.get("after_line")
        return self.keeping_approvals(path, lambda: disabled.enable(
            self.root, body.get("id") or "", atomic, None if after_line is None else int(after_line),
            body.get("line_text")))

    def keeping_approvals(self, path: str, change):
        """Run `change` on the file at `path`; a section approved before it stays approved with its new text, since
        the person made the change. The errors of `disabled.py` become this module's own."""
        with self.lock:
            state = self.read()
            approved_before = {s["key"] for s in self.file_status(path, state) if s["status"] == "approved"}
            try:
                result = change()
            except disabled.Lost as error:
                raise LostPlace(str(error)) from error
            except disabled.Changed as error:
                raise Conflict(str(error)) from error
            except disabled.Invalid as error:
                raise Invalid(str(error)) from error
            approved = state["files"].setdefault(path, {})
            for section in sections((self.root / path).read_text(encoding="utf-8")):
                if section.key in approved_before:
                    approved[section.key] = section.text
            self.prune(state)
            self.write(state)
            return result

    def threads(self, is_harness: bool) -> list[dict]:
        """The open threads on the files of one side, the earliest first. Each has the `path` and the `key` of its part, also for a
        term, and the `quote` it stands on: without one of its own, the part's heading. The threads on a deleted file come back
        with the file."""
        state, reviewed_paths = self.read(), set(context_files(self.root, is_harness))
        found = [thread for thread in threads(state["comments"]) if thread["path"] in reviewed_paths]
        if not is_harness:
            found += [{**thread, "path": GLOSSARY, "key": thread["term"]} for thread in threads(state["glossary"]["comments"])]
        for thread in found:
            heading = thread["key"] if thread["path"] == GLOSSARY else thread["key"].rsplit(SEPARATOR, 1)[-1]
            thread["quote"] = thread.get("quote") or (SHOWN_TOP if heading == TOP else heading)
        return sorted(found, key=lambda thread: thread["at"])

    def comment(self, body: dict) -> dict:
        """Keep a comment of the user on a section, or their reply in a thread."""
        with self.lock:
            state = self.read()
            if body.get("answers"):
                # The section may have changed name since the thread began.
                opener = find_comment(state["comments"], body["answers"])
                place = {"path": opener["path"], "key": opener["key"]}
            else:
                place = {"path": body.get("path") or "", "key": body.get("key") or ""}
                self.current(place["path"], {place["key"]: None})
            comment = add_comment(state["comments"], place, body, by="user")
            self.write(state)
            return comment

    def resolve(self, body: dict) -> None:
        with self.lock:
            state = self.read()
            settle_comment(state["comments"], body)
            self.write(state)

    def restore_comment(self, body: dict) -> None:
        with self.lock:
            state = self.read()
            restore_comment(state["comments"], body.get("comment") or {})
            self.write(state)

    def reply(self, comment_id: str, text: str) -> dict:
        """Answer the thread of a comment as the agent."""
        with self.lock:
            state = self.read()
            answer = answer_thread(state["comments"], comment_id, text)
            self.write(state)
            return answer
