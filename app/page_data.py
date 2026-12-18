#!/usr/bin/env python3
"""What the user saves on a kulmine page, kept for the agent: the reply a page composes, the comments on a session page.

Each page served by kulmine's web app (`/pages/<path>`) has its own store of collections of JSON documents, which the
page reads and writes through `/api/page-data` and the agent through this command. The store lives under
`$KULMINE_APP_HOME/page-data` (by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`), outside the project, so
what the user writes there never reaches git.

    page_data.py data FILE [COLLECTION]      print the page's documents as JSON: {collection: {id: document}}, or only
                                             COLLECTION's {id: document}
    page_data.py put FILE COLLECTION ID JSON  write a document as the agent; ID `-` makes a new one, JSON `null`
                                             deletes it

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
    options = parser.parse_args(argv)
    page = options.file.resolve()
    if page.suffix != ".html" or not page.is_file():
        parser.error(f"{options.file} is not a page file")
    if options.command == "data":
        collections = read(page)
        print(json.dumps(collections.get(options.collection, {}) if options.collection else collections,
                         ensure_ascii=False, indent=1))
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
