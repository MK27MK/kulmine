#!/usr/bin/env python3
"""What the user saves on a kulmine page: for the agent, the reply a page composes and the comments on its text; for
themselves, the passages marked for later.

Each page served by kulmine's web app (`/pages/<path>`) has its own store of collections of JSON documents, which the
page reads and writes through `/api/page-data` and the agent through this command. The store lives under
`$KULMINE_APP_HOME/page-data` (by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`), outside the project, so
what the user writes there never reaches git.

    page_data.py data FILE [COLLECTION]      print the page's documents as JSON: {collection: {id: document}}, or only
                                             COLLECTION's {id: document}
    page_data.py put FILE COLLECTION ID JSON  write a document as the agent; ID `-` makes a new one, JSON `null`
                                             deletes it
    page_data.py comments [--all]             print the comment threads waiting for the agent on every page of every
                                             project, one JSON line each; with --all the answered ones too
    page_data.py reply FILE COMMENT TEXT      answer a comment's thread as the agent

FILE is the page's file in `.kulmine/pages/` of the git repository around it. Standard library only, Python 3.9 or
later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("KULMINE_APP_HOME")
            or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "kulmine-app")
PAGES = Path(".kulmine") / "pages"
OPERATIONS = ("add", "set", "update", "delete")
_lock = threading.Lock()


class Invalid(ValueError):
    pass


def file_of(page: Path) -> Path:
    """Where the store of the page at absolute path `page` is kept."""
    return HOME / "page-data" / (hashlib.sha256(str(page).encode()).hexdigest()[:24] + ".json")


def read(page: Path) -> dict:
    try:
        stored = json.loads(file_of(page).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stored.get("collections") or {}


def write(page: Path, collection: str, doc_id: str | None, operation: str, doc) -> str:
    """Apply `operation` to one document and return its id: `add` makes a new id, `set` replaces, `update` merges, `delete`
    removes."""
    if operation not in OPERATIONS:
        raise Invalid(f"operation must be one of {', '.join(OPERATIONS)}")
    if not collection or not isinstance(collection, str) or "/" in collection:
        raise Invalid("collection must be a name without /")
    if operation != "delete" and not isinstance(doc, dict):
        raise Invalid("doc must be a JSON object")
    if operation == "add":
        doc_id = uuid.uuid4().hex[:20]
    if not doc_id or not isinstance(doc_id, str):
        raise Invalid("id is missing")
    with _lock:
        collections = read(page)
        documents_by_id = collections.setdefault(collection, {})
        if operation == "delete":
            documents_by_id.pop(doc_id, None)
        elif operation == "update":
            documents_by_id[doc_id] = {**documents_by_id.get(doc_id, {}), **doc}
        else:
            documents_by_id[doc_id] = doc
        target = file_of(page)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps({"page": str(page), "collections": collections}, ensure_ascii=False),
                             encoding="utf-8")
        temporary.replace(target)
    return doc_id


def thread(collections: dict, comment_id: str) -> list[dict]:
    """A comment's turns in order: the user's comment, the agent's first answer when the comment holds one as `reply`,
    then the `replies` documents that name it."""
    comment = (collections.get("comments") or {}).get(comment_id) or {}
    turns = [{"role": "user", "text": comment.get("text", ""), "at": comment.get("at", "")}]
    if comment.get("reply"):
        turns.append({"role": "agent", "text": comment["reply"], "at": comment.get("at", "")})
    later = [reply for reply in (collections.get("replies") or {}).values()
             if isinstance(reply, dict) and reply.get("comment") == comment_id]
    return turns + sorted(later, key=lambda reply: str(reply.get("at", "")))


def comment_threads(every_thread: bool = False) -> list[dict]:
    """The comment threads on every page whose store this machine keeps, oldest first: by default only the ones whose
    last turn is not the agent's. A page whose file is gone is skipped."""
    threads = []
    for store in sorted((HOME / "page-data").glob("*.json")):
        try:
            stored = json.loads(store.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        page, collections = Path(stored.get("page") or ""), stored.get("collections") or {}
        if not page.is_file():
            continue
        for comment_id, comment in (collections.get("comments") or {}).items():
            turns = thread(collections, comment_id)
            if every_thread or turns[-1]["role"] != "agent":
                threads.append({"page": str(page), "comment": comment_id, "quote": comment.get("quote", ""),
                                "occurrence": comment.get("nth", 0) + 1,
                                "section": comment.get("section") or comment.get("msg") or "", "thread": turns})
    return sorted(threads, key=lambda found: str(found["thread"][0]["at"]))


def page_file(root: Path, relative: str) -> Path | None:
    """The page at `relative` inside the project's pages folder, or None if it is not one."""
    folder = (root / PAGES).resolve()
    page = (folder / relative).resolve()
    if page.suffix != ".html" or not page.is_file() or not page.is_relative_to(folder):
        return None
    return page


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine page", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    reading = commands.add_parser("data", help="print what the user saved on the page")
    reading.add_argument("file", type=Path)
    reading.add_argument("collection", nargs="?")
    put = commands.add_parser("put", help="write a document as the agent (ID - makes a new one, JSON null deletes)")
    put.add_argument("file", type=Path)
    put.add_argument("collection")
    put.add_argument("id")
    put.add_argument("json")
    listing = commands.add_parser("comments", help="print the comment threads waiting for the agent, on every page")
    listing.add_argument("--all", action="store_true", help="the answered threads too")
    answering = commands.add_parser("reply", help="answer a comment's thread as the agent")
    answering.add_argument("file", type=Path)
    answering.add_argument("comment")
    answering.add_argument("text")
    options = parser.parse_args(argv)
    if options.command == "comments":
        for found in comment_threads(options.all):
            print(json.dumps(found, ensure_ascii=False))
        return 0
    page = options.file.resolve()
    if page.suffix != ".html" or not page.is_file():
        parser.error(f"{options.file} is not a page file")
    if options.command == "data":
        collections = read(page)
        print(json.dumps(collections.get(options.collection, {}) if options.collection else collections,
                         ensure_ascii=False, indent=1))
        return 0
    if options.command == "reply":
        if options.comment not in (read(page).get("comments") or {}):
            parser.error(f"{options.file} has no comment {options.comment}")
        print(write(page, "replies", None, "add", {"comment": options.comment, "role": "agent", "text": options.text,
                                                   "at": datetime.now(timezone.utc).isoformat()}))
        return 0
    try:
        doc = json.loads(options.json)
        operation = "delete" if doc is None else "add" if options.id == "-" else "set"
        print(write(page, options.collection, None if options.id == "-" else options.id, operation, doc))
    except (Invalid, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
