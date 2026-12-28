#!/usr/bin/env python3
"""The review status of a project's markdown files and glossary: which parts of them a person has approved.

The files under review are every markdown file git tracks or would track (untracked files that `.gitignore` does not
exclude), outside `vendor/`, `node_modules/` and `.kulmine/`. They have two sides: the harness files, which instruct the
agent (`hooks/instructions/harness_files.py`) and which the user manages on the Architecture screen, and the project
context, all the others, on the Context screen. A file has sections, one per heading, plus the text before the first
heading (`file_sections.py`); a section's key is the path of headings that leads to it, such as `Rules › Before committing`.
A section has elements, such as a paragraph or a list item (`elements.py`), and the person approves each of them or all of a
section at once (`section_review.py`). The root `GLOSSARY.md` has terms in place of sections
(`skills/domain-modeling/scripts/glossary.py`).

An approval holds the exact text the person approved, so an element the agent changes afterwards shows as changed, with
the approved text beside it, until the person approves it again. It follows its text to the new name of a renamed file or
heading (`renamed_approvals.py`); the state takes the new names at its next write. Approvals and comments live in
`.kulmine/approvals.json`, committed with the project so every clone and cloud session sees them. The older glossary
state files, `.glossary.json` and `.kulmine/glossary.json`, are read into it once and removed at the next write.

A comment is `{id, path, key, by, text, at, resolved}`, with `quote` and `nth` when it stands on a passage of its section
(the passage's words, and how many times the section holds them before it) and `answers`, the id of the comment that opened
its thread, when it answers one. A comment on a term has `term` in place of `path` and `key`.

Status of a section: `approved` (each of its elements is, and none is missing), `changed` (approved whole once, an element
differs since), `new` (never approved whole). A heading with only subsections under it follows their status and is left out
of the counts. Standard library only, Python 3.9 or later.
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
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

import carried_approvals
import disabled
import renamed_approvals
import section_review
from elements import read_approved
from file_sections import FENCE, SEPARATOR, TOP, Section, line_numbers, line_ranges, normal, section_lines, sections  # noqa: F401
from section_review import NO_TEXTS, SectionReview

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hooks" / "instructions"))
import harness_files  # noqa: E402

STORE = Path(".kulmine") / "approvals.json"
OLD_GLOSSARY_STATES = (Path(".glossary.json"), Path(".kulmine") / "glossary.json")
GLOSSARY = "GLOSSARY.md"
EXCLUDED_DIRS = {"vendor", "node_modules", ".kulmine"}
CODE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1|`[^`\n]+`", re.MULTILINE | re.DOTALL)
# A decision the user has still to make, as `skills/config/project-files.md` marks it in a file. GitHub's Spec Kit has the same mark.
OPEN_QUESTION = re.compile(r"\[NEEDS CLARIFICATION:(?:[^\[\]]|\[[^\[\]]*\])*\]?")
# The words the screen shows for the text before the first heading.
SHOWN_TOP = "Top of the file"
# The most matches a search answers with.
N_OF_SHOWN_MATCHES = 60


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def open_questions(source: str) -> list[str]:
    """The decisions the file leaves to the user, outside the code that quotes the mark."""
    return OPEN_QUESTION.findall(CODE.sub("", source))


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


# ---------------------------------------------------------------------------------------------------------------------
# The approved texts in the state, by path and by the key of the section.

def texts_of(state: dict, path: str, key: str) -> dict:
    """The approved texts of a section, in the form of `section_review.py`."""
    return {"approved": state["files"].get(path, {}).get(key), "partly": state.get("partly", {}).get(path, {}).get(key)}


def keep_texts(state: dict, path: str, texts_by_key: dict[str, dict], keys_in_order: list[str]) -> None:
    """Write the approved texts of some sections of a file. A map keeps its order, and a new section takes its place in the
    order of the file, so that an undo gives back the same state."""
    for state_name, text_name in (("files", "approved"), ("partly", "partly")):
        texts_by_path = state.setdefault(state_name, {})
        kept_text_by_key = dict(texts_by_path.get(path, {}))
        for key, texts in texts_by_key.items():
            if texts.get(text_name) is None:
                kept_text_by_key.pop(key, None)
            else:
                insert_in_order(kept_text_by_key, key, str(texts[text_name]), keys_in_order)
        if kept_text_by_key:
            insert_in_order(texts_by_path, path, kept_text_by_key, sorted({*texts_by_path, path}))
        else:
            texts_by_path.pop(path, None)
    if not state["partly"]:
        # A state without partly approved sections reads as it did before they existed.
        del state["partly"]


def approved_text_by_key(state: dict, path: str) -> dict[str, str]:
    """The approved texts of a file, whole sections and partly approved ones."""
    return {**state.get("partly", {}).get(path, {}), **state["files"].get(path, {})}


def follow_file(state: dict, old_path: str, path: str) -> None:
    """Give a renamed file its approvals and its comments."""
    texts_by_key = {key: texts_of(state, old_path, key) for key in approved_text_by_key(state, old_path)}
    keep_texts(state, old_path, dict.fromkeys(texts_by_key, NO_TEXTS), list(texts_by_key))
    keep_texts(state, path, texts_by_key, list(texts_by_key))
    for comment in state["comments"]:
        if comment["path"] == old_path:
            comment["path"] = path


def follow_sections(state: dict, path: str, found_sections: list[Section]) -> None:
    """Give the renamed sections of a file their approvals and their comments."""
    new_by_old = renamed_approvals.new_keys(approved_text_by_key(state, path), found_sections)
    if not new_by_old:
        return
    texts_by_key = {new_key: texts_of(state, path, old_key) for old_key, new_key in new_by_old.items()}
    keep_texts(state, path, {**dict.fromkeys(new_by_old, NO_TEXTS), **texts_by_key},
               [section.key for section in found_sections])
    for comment in state["comments"]:
        if comment["path"] == path:
            comment["key"] = new_by_old.get(comment["key"], comment["key"])


def parts_by_section(placed_parts: list[dict], ranges: list[tuple[int, int]]) -> list[list[dict]]:
    """The disabled parts whose place is in each section of a file, from the line ranges of the sections. The first section
    takes the parts above it too."""
    return [[part for part in placed_parts if (first if index else 0) <= part.get("after_line", part.get("line", 0)) < end]
            for index, (first, end) in enumerate(ranges)]


def has_only_subsections(review: SectionReview, reviews: list[SectionReview]) -> bool:
    """Whether a section is a heading with nothing but subsections under it, so nobody reviews it on its own."""
    return review.is_heading_alone and any(other.section.parent == review.section.key for other in reviews)


def statuses(reviews: list[SectionReview]) -> list[str]:
    """The status of each section of a file. A heading with only subsections has the status they share, else `changed`."""
    found_statuses: list[str] = []
    for index, review in enumerate(reviews):
        if not has_only_subsections(review, reviews):
            found_statuses.append(review.status)
            continue
        statuses_below = set()
        for other in reviews[index + 1:]:
            if other.section.level <= review.section.level:
                break
            if not has_only_subsections(other, reviews):
                statuses_below.add(other.status)
        found_statuses.append(statuses_below.pop() if len(statuses_below) == 1 else "changed")
    return found_statuses


def element_answers(review: SectionReview, numbers: list[int]) -> list[dict]:
    """The elements of a section as the page reads them. `numbers` are the numbers in the file of the section's lines, and
    `before` counts the lines of the approved text from 1."""
    answers = []
    for comparison in review.comparisons:
        current, approved = comparison.current, comparison.approved
        element = current or approved
        answers.append({
            "id": comparison.id, "kind": element.kind, "depth": element.depth, "name": element.name, "status": comparison.status,
            "first": numbers[current.first] if current else None, "last": numbers[current.last] if current else None,
            "before": {"first": approved.first + 1, "last": approved.last + 1}
            if comparison.status in ("changed", "removed") else None})
    return answers


def insert_in_order(mapping: dict, key: str, entry, keys_in_order: list[str]) -> None:
    """Set `mapping[key]`; a new key goes before the first one that follows it in `keys_in_order`."""
    if key not in mapping:
        keys_after = set(keys_in_order[keys_in_order.index(key) + 1:])
        next_key = next((other_key for other_key in mapping if other_key in keys_after), None)
        entries_after = {} if next_key is None else {
            other_key: mapping.pop(other_key) for other_key in list(mapping)[list(mapping).index(next_key):]}
        mapping[key] = entry
        mapping.update(entries_after)
    mapping[key] = entry


@contextmanager
def disabling_errors() -> Iterator[None]:
    """The errors of `disabled.py` as this module's own."""
    try:
        yield
    except disabled.Lost as error:
        raise LostPlace(str(error)) from error
    except disabled.Changed as error:
        raise Conflict(str(error)) from error
    except disabled.Invalid as error:
        raise Invalid(str(error)) from error


class Store:
    """`.kulmine/approvals.json`: `files` maps a path to its approved sections (key to text), `partly` maps it to the sections
    in their first review with some elements approved (key to the text of those), `comments` holds the comments on sections,
    `glossary` the glossary's own state (`approved` terms and `comments`)."""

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
        self.follow_files(state)
        return state

    def follow_files(self, state: dict) -> None:
        """Give the files renamed since the last write their approvals."""
        approved_paths = {*state["files"], *state.get("partly", {})}
        gone_paths = [path for path in sorted(approved_paths) if not (self.root / path).is_file()
                      or harness_files.has_moved(self.root / path, approved_text_by_key(state, path).values())]
        if gone_paths:
            source_by_path = {path: self.source_of(path) or "" for path in context_files(self.root) if path not in approved_paths}
            for old_path, path in renamed_approvals.new_paths(
                    {path: list(approved_text_by_key(state, path).values()) for path in gone_paths}, source_by_path).items():
                follow_file(state, old_path, path)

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

    def file_status(self, path: str) -> list[dict]:
        """Every section of `path` with its place in the outline, its status, its text, its elements, the parts disabled in it
        and the number of its threads that wait for the agent. `compared` is its approved text without the parts disabled
        since: the page shows those at their place, and the comparison would show them again as removed."""
        state = self.read()
        source = self.source_of(path)
        if source is None:
            return []
        source_lines = source.split("\n")
        placed_parts, _ = disabled.layout(self.root, path, source)
        reviews = self.reviews(path, source, state)
        n_of_open_threads_by_key = Counter(thread["key"] for thread in open_threads(state["comments"]) if thread["path"] == path)
        ranges = line_ranges([review.section for review in reviews], len(source_lines))
        section_answers = []
        for review, status, (first, end), body, own_parts in zip(reviews, statuses(reviews), ranges, section_lines(source),
                                                                 parts_by_section(placed_parts, ranges)):
            section = review.section
            compared = None if review.compared_text is None else read_approved(review.compared_text, section.is_top).text
            section_answers.append({
                "key": section.key, "heading": section.heading, "line": section.line, "level": section.level,
                "parent": section.parent, "text": section.text, "status": status, "compared": compared,
                "is_first_review": review.is_first_review,
                "elements": element_answers(review, line_numbers(source_lines, first, end)),
                "n_of_open_threads": n_of_open_threads_by_key[section.key],
                "lines": [{"number": number, "text": text} for number, text in body],
                "disabled": own_parts})
        return section_answers

    def source_of(self, path: str) -> str | None:
        """The text of a file, None when it is gone or not a text."""
        try:
            return (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def reviews(self, path: str, source: str, state: dict) -> list[SectionReview]:
        """The review of each section of a file."""
        found_sections = sections(source)
        follow_sections(state, path, found_sections)
        # An approved text still holds the parts disabled before kulmine kept their approvals on them.
        part_by_id = {part["id"]: part for part in disabled.file_parts(disabled.read(self.root), path) if "approvals" not in part}
        placed_parts = disabled.layout(self.root, path, source)[0] if part_by_id else []
        reviews = []
        ranges = line_ranges(found_sections, source.count("\n") + 1)
        for section, own_parts in zip(found_sections, parts_by_section(placed_parts, ranges)):
            texts = texts_of(state, path, section.key)
            compared_text = section_review.text_of(texts)
            if compared_text is not None and normal(compared_text) != section.text:
                for part in own_parts:
                    if part["id"] in part_by_id:
                        compared_text = disabled.without_part(compared_text, part_by_id[part["id"]])
            reviews.append(SectionReview(section, texts, None if compared_text is None else normal(compared_text)))
        return reviews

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
            reviews = self.reviews(path, self.source_of(path) or "", state)
            counts = {"approved": 0, "changed": 0, "new": 0, **Counter(
                review.status for review in reviews if not has_only_subsections(review, reviews))}
            files.append({"path": path, "is_harness": harness_files.is_harness_path(path), **counts,
                          "comments": n_of_open_threads_by_path[path]})
        glossary = self.glossary_counts(state)
        if glossary is not None:
            files.append({"path": GLOSSARY, "is_harness": False, **glossary})
        return files

    def glossary_counts(self, state: dict) -> dict | None:
        if not (self.root / GLOSSARY).is_file():
            return None
        return {"approved": 0, "changed": 0, "new": 0, **Counter(term["status"] for term in self.term_status(state)),
                "comments": len(open_threads(state["glossary"]["comments"]))}

    def review_status(self, path: str) -> list[dict]:
        """The sections of `path` that people review, each with its status, its approved text and its elements; for the root
        GLOSSARY.md, its terms, without elements."""
        if path == GLOSSARY:
            return self.term_status(self.read())
        section_answers = self.file_status(path)
        parent_keys = {section["parent"] for section in section_answers}
        # A heading with only subsections has nothing of its own to review.
        return [section for section in section_answers
                if section["elements"] or "\n" in section["text"] or section["key"] not in parent_keys]

    def term_status(self, state: dict) -> list[dict]:
        source = self.source_of(GLOSSARY)
        if source is None:
            return []
        glossary = glossary_parser()
        term_answers = []
        for term in glossary.terms(glossary.parse(source)):
            approved_term = state["glossary"]["approved"].get(term.name)
            is_approved = approved_term is not None and glossary.normal(approved_term) == glossary.normal(term.text())
            term_answers.append({
                "key": term.name, "status": "new" if approved_term is None else "approved" if is_approved else "changed",
                "compared": None if approved_term is None else glossary.render(
                    approved_term["name"], approved_term["definition"], approved_term["avoid"], approved_term.get("aliases", ""))})
        return term_answers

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

    def checked_source(self, path: str, seen_text_by_key: dict[str, str | None]) -> str:
        """The text of `path`; Conflict if one of these sections no longer has the text the page saw."""
        if not is_context(path) or path not in context_files(self.root):
            raise Invalid(f"{path} is no longer in the project. Reload the page.")
        source = (self.root / path).read_text(encoding="utf-8")
        section_by_key = {section.key: section for section in sections(source)}
        for key, seen_text in seen_text_by_key.items():
            section = section_by_key.get(key)
            if section is None or (seen_text is not None and normal(seen_text) != section.text):
                raise Conflict(f"“{key}” changed in {path}. Review the new text.")
        return source

    def approve(self, body: dict) -> dict:
        """Approve parts of a file, as long as none changed since the page read them: `sections` maps each key to
        `{text, elements}`, the text the page saw and the ids of the elements to approve, None for the whole section. With
        `approved` false it takes the approvals back, and `earlier` maps a key to the approved texts to compare with again.
        Returns in `replaced` the approved texts of each section before the change, for `restore_approvals`."""
        path, sections_seen, earlier_by_key = body.get("path") or "", body.get("sections") or {}, body.get("earlier") or {}
        with self.lock:
            state = self.read()
            source = self.checked_source(path, {key: seen.get("text") for key, seen in sections_seen.items()})
            review_by_key = {review.section.key: review for review in self.reviews(path, source, state)}
            texts_by_key = {}
            for key, seen in sections_seen.items():
                review, element_ids = review_by_key[key], seen.get("elements")
                if set(element_ids or ()) - {comparison.id for comparison in review.comparisons}:
                    raise Conflict(f"“{key}” changed in {path}. Review the new text.")
                texts_by_key[key] = (section_review.approve(review, element_ids) if body.get("approved", True)
                                     else section_review.take_back(review, element_ids, earlier_by_key.get(key)))
            return self.replace_texts(state, path, texts_by_key, list(review_by_key))

    def restore_approvals(self, body: dict) -> dict:
        """Put back the approved texts of some sections of a file, the undo of `approve`: `approvals` in the form of
        `replaced`."""
        path, texts_by_key = body.get("path") or "", body.get("approvals") or {}
        with self.lock:
            state = self.read()
            keys_in_order = [section.key for section in sections(self.checked_source(path, dict.fromkeys(texts_by_key)))]
            return self.replace_texts(state, path, texts_by_key, keys_in_order)

    def replace_texts(self, state: dict, path: str, texts_by_key: dict[str, dict], keys_in_order: list[str]) -> dict:
        """Write the approved texts of some sections and return the ones they replace."""
        replaced_texts_by_key = {key: texts_of(state, path, key) for key in texts_by_key}
        keep_texts(state, path, texts_by_key, keys_in_order)
        self.prune(state)
        self.write(state)
        return {"replaced": replaced_texts_by_key}

    def prune(self, state: dict) -> None:
        """Drop the approvals of files that no longer exist and of sections no longer in their file."""
        files = set(context_files(self.root))
        for path in {**state["files"], **state.get("partly", {})}:
            source = self.source_of(path) if path in files else ""
            if source is None:
                continue
            found_sections = sections(source)
            follow_sections(state, path, found_sections)
            keys = [section.key for section in found_sections]
            keep_texts(state, path, dict.fromkeys(approved_text_by_key(state, path).keys() - set(keys), NO_TEXTS), keys)

    def move_claude_text(self, claude_file: Path) -> Path:
        """Move the text of a `CLAUDE.md` to the end of its `AGENTS.md` with its approvals and its comments, and return the
        `AGENTS.md`. The text goes to one known place, so each section finds its new key by its position, also under a
        heading the file has twice."""
        agents_file, import_line = harness_files.shared_file(claude_file), harness_files.import_line(claude_file)
        old_path, path = (file.relative_to(self.root).as_posix() for file in (claude_file, agents_file))
        with self.lock:
            state = self.read()
            has_state = old_path in {*state["files"], *state.get("partly", {}), *(comment["path"] for comment in state["comments"])}
            old_sections, sections_above = sections(self.source_of(old_path) or ""), sections(self.source_of(path) or "")
            follow_sections(state, old_path, old_sections)
            follow_sections(state, path, sections_above)
            moved_sections = sections(harness_files.own_text(claude_file))
            harness_files.move_text(claude_file)
            sections_now = sections(self.source_of(path) or "")
            # A text without a heading joins the last section of the file.
            is_joined = bool(sections_above) and moved_sections[0].is_top
            new_sections = sections_now[len(sections_above) - is_joined:]
            if not has_state or len(new_sections) != len(moved_sections):
                # An open code block above takes the moved headings in: that text is to review again.
                return agents_file
            # Without such a text, the top of the `CLAUDE.md` held only the import, which stays.
            old_sections = [section for section in old_sections if not section.is_top or moved_sections[0].is_top]
            new_by_old = {old.key: new.key for old, new in zip(old_sections, new_sections)}
            texts_by_key = {new_by_old[old.key]: {
                name: text and harness_files.without_import(text, import_line)
                for name, text in texts_of(state, old_path, old.key).items()} for old in old_sections}
            if is_joined:
                joined_section = new_sections[0]
                reviews = [SectionReview(section, texts, section_review.text_of(texts)) for section, texts in (
                    (sections_above[-1], texts_of(state, path, joined_section.key)),
                    (moved_sections[0], texts_by_key[joined_section.key]))]
                versions = [(comparison.current, comparison.approved) for review in reviews for comparison in review.comparisons]
                texts_by_key[joined_section.key] = section_review.texts_with(joined_section, versions, reviews[0].is_first_review)
            keep_texts(state, old_path, dict.fromkeys(new_by_old, NO_TEXTS), list(new_by_old))
            keep_texts(state, path, texts_by_key, [section.key for section in sections_now])
            for comment in state["comments"]:
                if comment["path"] != old_path or comment["key"] not in new_by_old or comment.get("quote") == import_line:
                    continue
                if is_joined and comment["key"] == TOP and comment.get("quote"):
                    comment["nth"] = comment.get("nth", 0) + sections_above[-1].text.count(comment["quote"])
                comment.update(path=path, key=new_by_old[comment["key"]])
            self.write(state)
        return agents_file

    def disable(self, body: dict) -> dict:
        """Cut a part out of a file under review and keep it in `.kulmine/disabled.json` (`disabled.py`)."""
        path = body.get("path") or ""
        if path not in context_files(self.root):
            raise Invalid(f"{path} is no longer in the project. Reload the page.")
        with self.lock, disabling_errors():
            state, old_source = self.read(), disabled.source_of(self.root, path)
            reviews = self.reviews(path, self.source_of(path) or "", state)
            part, offset = disabled.disable(
                self.root, path, body.get("start") or {}, body.get("end") or {}, body.get("text") or "", atomic)
            texts_by_key, part_approvals = carried_approvals.after_disable(
                old_source, disabled.source_of(self.root, path), offset, reviews, part)
            disabled.keep_approvals(self.root, part["id"], part_approvals, atomic)
            self.replace_texts(state, path, texts_by_key, list(texts_by_key))
        return {"id": part["id"]}

    def enable(self, body: dict) -> dict:
        """Put a disabled part back in its file: at its place, or after the line `after_line` the person picked. Returns where
        its text now is."""
        part_id, after_line = body.get("id") or "", body.get("after_line")
        with self.lock, disabling_errors():
            state = self.read()
            part = next((part for part in disabled.read(self.root)["parts"] if part["id"] == part_id), None)
            path = part["path"] if part else ""
            reviews = self.reviews(path, self.source_of(path) or "", state) if part else []
            old_source = disabled.source_of(self.root, path) if (self.root / path).is_file() else ""
            place, offset = disabled.enable(
                self.root, part_id, atomic, None if after_line is None else int(after_line), body.get("line_text"))
            texts_by_key = carried_approvals.after_enable(
                old_source, disabled.source_of(self.root, path), offset, reviews, part, after_line is None)
            self.replace_texts(state, path, texts_by_key, list(texts_by_key))
        return place

    def threads(self, is_harness: bool) -> list[dict]:
        """The open threads on the files of one side, the earliest first. Each has the `path` and the `key` of its part, also for a
        term, and the `quote` it stands on: without one of its own, the part's heading. The threads on a deleted file come back
        with the file."""
        state, reviewed_paths = self.read(), set(context_files(self.root, is_harness))
        for path in {comment["path"] for comment in state["comments"] if not comment["resolved"]} & reviewed_paths:
            follow_sections(state, path, sections(self.source_of(path) or ""))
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
                self.checked_source(place["path"], {place["key"]: None})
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
