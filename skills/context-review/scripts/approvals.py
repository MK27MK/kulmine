#!/usr/bin/env python3
"""The review status of a project's context: which parts of its markdown files and glossary a person has approved.

Context is every markdown file git tracks or would track (untracked files that `.gitignore` does not exclude), outside
`vendor/`, `node_modules/` and `.kulmine/`. Each file is split into sections, one per heading, plus the text before
the first heading; a section's key is the path of headings that leads to it, such as `Rules › Before committing`. The
root `GLOSSARY.md` is reviewed term by term by `skills/domain-modeling/scripts/glossary.py` instead.

An approval holds the exact text the person approved, so a section the agent changes afterwards shows as changed, with
the approved text beside it, until the person approves it again. Approvals and comments live in
`.kulmine/approvals.json`, committed with the project so every clone and cloud session sees them. The older glossary
state files, `.glossary.json` and `.kulmine/glossary.json`, are read into it once and removed at the next write.

Status of a section: `approved` (its text is the approved text), `changed` (approved once, the text differs since),
`new` (never approved). Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

STORE = Path(".kulmine") / "approvals.json"
OLD_GLOSSARY_STATES = (Path(".glossary.json"), Path(".kulmine") / "glossary.json")
GLOSSARY = "GLOSSARY.md"
EXCLUDED_DIRS = {"vendor", "node_modules", ".kulmine"}
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^[ \t]*(```|~~~)")
SEPARATOR = " › "
TOP = "(top of the file)"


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


def context_files(root: Path) -> list[str]:
    """The markdown files of the project, relative to its root, the root GLOSSARY.md left out."""
    try:
        listed = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "--", "*.md"],
                                capture_output=True, text=True, check=True, timeout=20).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    return sorted({path for path in listed.splitlines() if is_context(path) and (root / path).is_file()})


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


class Store:
    """`.kulmine/approvals.json`: `files` maps a path to its approved sections (key to text), `comments` holds the
    comments on sections, `glossary` the glossary page's own state (`approved` terms and `comments`)."""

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
        """Every section of `path` with its status, its text and, when changed, the approved text."""
        state = state or self.read()
        try:
            source = (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        approved = state["files"].get(path, {})
        comments = [c for c in state["comments"] if c["path"] == path]
        found = []
        for section in sections(source):
            before = approved.get(section.key)
            status = "new" if before is None else "approved" if normal(before) == section.text else "changed"
            found.append({"key": section.key, "heading": section.heading, "line": section.line, "text": section.text,
                          "status": status, "approved": before if status == "changed" else None,
                          "comments": [c for c in comments if c["key"] == section.key]})
        return found

    def summary(self) -> list[dict]:
        """Every context file with its count of sections in each status, and the glossary as `GLOSSARY.md`."""
        state = self.read()
        files = []
        for path in context_files(self.root):
            counts = {"approved": 0, "changed": 0, "new": 0}
            for section in self.file_status(path, state):
                counts[section["status"]] += 1
            open_comments = sum(1 for c in state["comments"] if c["path"] == path and c["by"] == "user"
                                and not c["resolved"])
            files.append({"path": path, **counts, "comments": open_comments})
        glossary = self.glossary_counts(state)
        if glossary is not None:
            files.append({"path": GLOSSARY, **glossary})
        return files

    def glossary_counts(self, state: dict) -> dict | None:
        if not (self.root / GLOSSARY).is_file():
            return None
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "domain-modeling" / "scripts"))
        import glossary  # the glossary page's parser; imported late because it imports this module
        counts = {"approved": 0, "changed": 0, "new": 0}
        for term in glossary.terms(glossary.parse((self.root / GLOSSARY).read_text(encoding="utf-8"))):
            before = state["glossary"]["approved"].get(term.name)
            counts["new" if before is None else "approved" if glossary.normal(before) == glossary.normal(term.text())
                   else "changed"] += 1
        counts["comments"] = sum(1 for c in state["glossary"]["comments"] if c["by"] == "user" and not c["resolved"])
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
        import glossary
        found = []
        for term in glossary.terms(glossary.parse((self.root / GLOSSARY).read_text(encoding="utf-8"))):
            before = state["glossary"]["approved"].get(term.name)
            if before is None or glossary.normal(before) != glossary.normal(term.text()):
                found.append({"key": term.name, "heading": term.name, "status": "new" if before is None else "changed",
                              "approved": None if before is None else glossary.render(
                                  before["name"], before["definition"], before["avoid"], before.get("aliases", ""))})
        return found

    # -----------------------------------------------------------------------------------------------------------------
    # Changes, made by the person through the review page

    def current(self, path: str, key: str, text: str | None) -> Section:
        """The section `key` of `path` as the file holds it now; Conflict if its text is no longer `text`."""
        if not is_context(path) or path not in context_files(self.root):
            raise Invalid(f"{path} is not a context file of this project")
        section = next((s for s in sections((self.root / path).read_text(encoding="utf-8")) if s.key == key), None)
        if section is None or (text is not None and normal(text) != section.text):
            raise Conflict(f"{key} changed in {path} since the page loaded it")
        return section

    def approve(self, body: dict) -> None:
        path, key = body.get("path") or "", body.get("key") or ""
        with self.lock:
            state = self.read()
            section = self.current(path, key, body.get("text"))
            approved = state["files"].setdefault(path, {})
            if body.get("approved", True):
                approved[key] = section.text
            else:
                approved.pop(key, None)
            self.prune(state)
            self.write(state)

    def approve_file(self, body: dict) -> None:
        """Approve every section of a file, as long as none changed since the page loaded them."""
        path, seen = body.get("path") or "", body.get("sections") or {}
        with self.lock:
            state = self.read()
            approved = state["files"].setdefault(path, {})
            for key, text in seen.items():
                approved[key] = self.current(path, key, text).text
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

    def comment(self, body: dict, by: str = "user") -> dict:
        text, path, key = (body.get("text") or "").strip(), body.get("path") or "", body.get("key") or ""
        if not text:
            raise Invalid("a comment needs text")
        with self.lock:
            state = self.read()
            self.current(path, key, None)
            comment = {"id": uuid.uuid4().hex[:8], "path": path, "key": key, "by": by, "text": text, "at": now(),
                       "resolved": False}
            state["comments"].append(comment)
            self.write(state)
            return comment

    def resolve(self, body: dict) -> None:
        with self.lock:
            state = self.read()
            comment = next((c for c in state["comments"] if c["id"] == body.get("id")), None)
            if comment is None:
                raise Invalid("no such comment")
            if body.get("delete"):
                state["comments"].remove(comment)
            else:
                comment["resolved"] = bool(body.get("resolved", True))
            self.write(state)

    def reply(self, comment_id: str, text: str) -> dict:
        target = next((c for c in self.read()["comments"] if c["id"] == comment_id), None)
        if target is None:
            raise Invalid(f"no comment {comment_id}")
        answer = self.comment({"path": target["path"], "key": target["key"], "text": text}, by="agent")
        self.resolve({"id": comment_id})
        return answer

    def open_comments(self) -> list[dict]:
        return [c for c in self.read()["comments"] if c["by"] == "user" and not c["resolved"]]
