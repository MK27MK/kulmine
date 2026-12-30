#!/usr/bin/env python3
"""What the user saves on a kulmine page: for the agent, the reply a page composes and the comments on its text; for
themselves, the passages marked for later.

Each page served by kulmine's web app (`/pages/<address>`) has its own store of collections of JSON documents, which
the page reads and writes through `/api/page-data` and the agent through this command. The store lives under
`$KULMINE_APP_HOME/page-data` (by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`), outside the project, so
what the user writes there never reaches git.

A page the user keeps in their knowledge base (KB) becomes a note there. Its store goes by the note's id, so comments
and replies follow the note through every rename. The address of a page is `plan/checkout.html` in the project's
`.kulmine/pages/`, `@local/plan/checkout.html` in its `.kulmine/local/`, either one after `@<project>/` in another project,
and `@kb/<id>.html` in the KB.

A screen of the app that takes comments has a store too, `@screen/<name>`, shared by every project because the screen
shows kulmine itself. The store goes by that address, so comments survive an update that moves kulmine's files.

    page_data.py data FILE [COLLECTION]      print the page's documents as JSON: {collection: {id: document}}, or only
                                             COLLECTION's {id: document}
    page_data.py put FILE COLLECTION ID JSON  write a document as the agent; ID `-` makes a new one, JSON `null`
                                             deletes it

FILE is the page's file, in `.kulmine/pages/` or `.kulmine/local/` of a project or in the KB, or the screen's file. The
comments that wait for the agent are part of the user's corrections (`corrections.py`), and their answers too.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows has no file locks of this kind: there two programs may save at once.
    fcntl = None  # type: ignore[assignment]

HOME = Path(os.environ.get("KULMINE_APP_HOME")
            or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "kulmine-app")
PAGES = Path(".kulmine") / "pages"
# The pages of a project without a tracker, which git ignores (`page_path` in `skills/pages/scripts/pages.py`).
LOCAL_PAGES = Path(".kulmine") / "local"
# The folders of a project's pages, by the start of their addresses. The last one matches every address.
FOLDER_BY_PREFIX = {"@local/": LOCAL_PAGES, "": PAGES}
# A page `shop.html` shows files too heavy for one HTML file, such as whole websites, from the folder `shop.files` beside it.
FILES_SUFFIX = ".files"
KB_ADDRESS = re.compile(r"@kb/([\w-]+)\.html")
PROJECT_ADDRESS = re.compile(r"@([0-9a-f]{8})/(.+)")
# The screens of the app that take comments, by the address of their store.
SCREEN_BY_ADDRESS = {"@screen/architecture": Path(__file__).resolve().parent / "architecture.html"}
TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
OPERATIONS = ("add", "set", "update", "delete", "take_back")
_lock = threading.Lock()


class Invalid(ValueError):
    pass


def stored_json(name: str) -> dict:
    """The content of a file of the app's own folder; {} before its first writing."""
    try:
        return dict(json.loads((HOME / name).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def store_json(name: str, content: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    temporary = (HOME / name).with_suffix(".tmp")
    temporary.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(HOME / name)


@contextmanager
def changed_json(name: str, completed: Callable[[dict], dict] = dict) -> Iterator[dict]:
    """The content of a file of the app's own folder, `completed` with its missing parts, to change in place: the end of
    the block saves it. Every web app and command of this computer waits for its turn."""
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / name).with_suffix(".lock").open("w") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        content = completed(stored_json(name))
        yield content
        store_json(name, content)


def project_of_page(page: str) -> str:
    """The root of the project that holds the page at this absolute path; "" for a file outside the pages of a project."""
    for folder in FOLDER_BY_PREFIX.values():
        root, separator, _ = page.partition(f"/{folder}/")
        if separator:
            return root
    return ""


def store_file(identity: str) -> Path:
    return HOME / "page-data" / (hashlib.sha256(identity.encode()).hexdigest()[:24] + ".json")


def file_of(page: Path) -> Path:
    """The file with the store of the page at absolute path `page`: by its path for a page of a project, by its id for
    one kept in the KB, by its address for a screen of the app."""
    for address, screen in SCREEN_BY_ADDRESS.items():
        if page == screen:
            return store_file(address)
    note_id = "" if project_of_page(str(page)) else id_in(page)
    return store_file(f"id:{note_id}" if note_id else str(page))


def id_in(page: Path) -> str:
    import note_text  # noqa: PLC0415

    try:
        return note_text.id_of(page.name, page.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""


def read(page: Path) -> dict:
    try:
        stored = json.loads(file_of(page).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stored.get("collections") or {}


def apply(collections: dict, collection: str, doc_id: str | None, operation: str, doc) -> str:
    """Apply `operation` to one document of `collections` and return its id: `add` makes a new id, `set` replaces, `update`
    merges, `delete` removes, `take_back` removes a comment or a reply until the agent answers it."""
    if operation not in OPERATIONS:
        raise Invalid(f"The operation must be one of {', '.join(OPERATIONS)}.")
    if not collection or not isinstance(collection, str) or "/" in collection:
        raise Invalid("The collection must be a name without a slash.")
    if operation not in ("delete", "take_back") and not isinstance(doc, dict):
        raise Invalid("The document must be a JSON object.")
    if operation == "add":
        doc_id = uuid.uuid4().hex[:20]
    if not doc_id or not isinstance(doc_id, str):
        raise Invalid("The document needs an id.")
    documents_by_id = collections.setdefault(collection, {})
    if operation == "take_back" and is_answered(collections, collection, doc_id):
        raise Invalid(f"The agent has already answered, so your {'comment' if collection == 'comments' else 'reply'} stays.")
    if operation in ("delete", "take_back"):
        documents_by_id.pop(doc_id, None)
    elif operation == "update":
        documents_by_id[doc_id] = {**documents_by_id.get(doc_id, {}), **doc}
    else:
        documents_by_id[doc_id] = doc
    return doc_id


def write(page: Path, collection: str, doc_id: str | None, operation: str, doc) -> str:
    """Run an operation of `apply` on the store of the page and return the document's id."""
    with _lock:
        collections = read(page)
        doc_id = apply(collections, collection, doc_id, operation, doc)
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


def is_answered(collections: dict, collection: str, message_id: str) -> bool:
    """Whether the agent wrote in the thread after this message of the user, a comment or a reply."""
    if collection == "comments":
        return any(turn["role"] == "agent" for turn in thread(collections, message_id))
    reply = (collections.get("replies") or {}).get(message_id) or {}
    turns = thread(collections, reply.get("comment", ""))
    return reply in turns and any(turn["role"] == "agent" for turn in turns[turns.index(reply) + 1:])


def comment_threads(every_thread: bool = False) -> list[dict]:
    """The comment threads on every page whose store this machine keeps, oldest first: by default only the ones whose
    last turn is not the agent's. A page whose file is gone is skipped."""
    threads = []
    page_by_store = {file_of(page): page for page in (*kept_pages(), *SCREEN_BY_ADDRESS.values())}
    for store in sorted((HOME / "page-data").glob("*.json")):
        try:
            stored = json.loads(store.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        # A page kept in the KB and a screen of the app may have another path since their last comment.
        page, collections = page_by_store.get(store, Path(stored.get("page") or "")), stored.get("collections") or {}
        if not page.is_file():
            continue
        for comment_id, comment in (collections.get("comments") or {}).items():
            turns = thread(collections, comment_id)
            if every_thread or turns[-1]["role"] != "agent":
                threads.append({"page": str(page), "comment": comment_id, "quote": comment.get("quote", ""),
                                "occurrence": comment.get("nth", 0) + 1,
                                "section": comment.get("section") or comment.get("msg") or "", "thread": turns})
    return sorted(threads, key=lambda found: str(found["thread"][0]["at"]))


# ---------------------------------------------------------------------------------------------------------------------
# The pages of every project, and the ones kept in the KB.

def project_id(root: Path) -> str:
    return hashlib.sha256(str(root).encode()).hexdigest()[:8]


def remember_project(root: Path) -> None:
    """Add the project to the ones whose pages the KB screen lists."""
    stored_projects = stored_json("projects.json")
    roots = stored_projects.get("roots") or []
    if str(root) not in roots:
        store_json("projects.json", {**stored_projects, "roots": sorted([*roots, str(root)])})


def projects() -> list[Path]:
    """The projects of this machine with a kulmine page: the ones the web app served, and the ones of the saved
    comments and replies."""
    roots = set(stored_json("projects.json").get("roots") or [])
    for store in (HOME / "page-data").glob("*.json"):
        try:
            page = str(json.loads(store.read_text(encoding="utf-8")).get("page") or "")
        except (OSError, ValueError):
            continue
        if root := project_of_page(page):
            roots.add(root)
    return sorted((Path(root) for root in roots if any((Path(root) / folder).is_dir() for folder in FOLDER_BY_PREFIX.values())),
                  key=lambda root: root.name.casefold())


def title_of(page: Path) -> str:
    title = TITLE.search(page.read_text(encoding="utf-8", errors="replace")[:4000])
    return html.unescape(" ".join(title[1].split())) if title else page.stem


def keep(root: Path, relative: str, note_id: str) -> None:
    """Record that the project's page is now the note with this id. The record also tells a page of kulmine, which may
    use the app's API, from any other HTML file of the KB."""
    store_json("kept-pages.json", {**stored_json("kept-pages.json"), note_id: {"root": str(root), "page": relative}})


def kept_id(root: Path, relative: str) -> str:
    """The id of the note this page of the project became; "" while it is still a page."""
    for note_id, origin in stored_json("kept-pages.json").items():
        if origin == {"root": str(root), "page": relative}:
            return note_id
    return ""


def kept_pages() -> list[Path]:
    """The HTML files of the user's KB that were pages of a project."""
    import kb  # noqa: PLC0415

    connected_kb, kept_ids = kb.connected(), stored_json("kept-pages.json").keys()
    if connected_kb is None or not kept_ids:
        return []
    private_folders = {Path(folder).parts for folder in kb.excluded(connected_kb)}
    pages = []
    for parent, children, files in os.walk(connected_kb):
        relative = Path(parent).relative_to(connected_kb)
        children[:] = [child for child in children
                       if not child.startswith(".") and (relative / child).parts not in private_folders]
        pages += [Path(parent, file) for file in files if file.casefold().endswith((".html", ".htm"))
                  and (relative / file).parts not in private_folders]
    return [page.resolve() for page in pages if id_in(page) in kept_ids]


def address_of(root: Path, page: Path) -> str | None:
    """The address of the page of the project at `root` with this resolved path, or None for a file outside its pages."""
    for prefix, folder in FOLDER_BY_PREFIX.items():
        pages_folder = (root / folder).resolve()
        if page.is_relative_to(pages_folder):
            return prefix + page.relative_to(pages_folder).as_posix()
    return None


def place_of(root: Path, address: str) -> Path | None:
    """Where the page at this address of the project belongs, even with no file there; None for an address that leads out of
    the project's pages."""
    prefix, folder = next((prefix, folder) for prefix, folder in FOLDER_BY_PREFIX.items() if address.startswith(prefix))
    pages_folder = (root / folder).resolve()
    page = (pages_folder / address.removeprefix(prefix)).resolve()
    return page if page.is_relative_to(pages_folder) else None


def in_its_project(root: Path, address: str) -> tuple[Path | None, str]:
    """The project an address leads to and the address inside it: `root` unless the address names another project, None for a
    project the app doesn't know."""
    elsewhere = PROJECT_ADDRESS.fullmatch(address)
    if elsewhere is None:
        return root, address
    return next((project for project in projects() if project_id(project) == elsewhere[1]), None), elsewhere[2]


def is_beside_a_page(address: str) -> bool:
    """Whether the address leads into the folder of a page's files, such as `report/shop.files/`."""
    return any(folder.endswith(FILES_SUFFIX) for folder in address.split("/")[:-1])


def file_beside_page(root: Path, address: str) -> Path | None:
    """The file at this address in the folder of a page's files; None when it is missing or the page is."""
    project_root, project_address = in_its_project(root, address)
    file = place_of(project_root, project_address) if project_root and is_beside_a_page(address) else None
    if file is None or not file.is_file():
        return None
    files_folder = next(folder for folder in file.parents if folder.name.endswith(FILES_SUFFIX))
    return file if files_folder.with_name(files_folder.name.removesuffix(FILES_SUFFIX) + ".html").is_file() else None


def page_file(root: Path, address: str) -> Path | None:
    """The page at this address of the web app, or None if there is none."""
    if is_beside_a_page(address):
        return None
    if kept := KB_ADDRESS.fullmatch(address):
        return next((page for page in kept_pages() if id_in(page) == kept[1]), None)
    project_root, project_address = in_its_project(root, address)
    page = place_of(project_root, project_address) if project_root else None
    return page if page and page.suffix == ".html" and page.is_file() else None


def stored_at(root: Path, address: str) -> Path | None:
    """The page or the screen with the store at this address, or None if there is none."""
    return SCREEN_BY_ADDRESS.get(address) or page_file(root, address)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine page", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    reading = commands.add_parser("data", help="print the user's replies, comments and marks on the page")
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
