#!/usr/bin/env python3
"""What the user saves on a kulmine page: for the agent, the reply a page composes and the comments on its text; for
themselves, the passages marked for later.

Each page served by kulmine's web app (`/pages/<address>`) has its own store of collections of JSON documents, which
the page reads and writes through `/api/page-data` and the agent through this command. The store is among the user's records
in their knowledge base (KB), `records.py`, and without a KB under git in `$KULMINE_APP_HOME/page-data` (by default
`${XDG_STATE_HOME:-~/.local/state}/kulmine-app`): never in the project, whose repository may be public.

A page the user keeps in the KB becomes a note there. Its store goes by the note's id, so comments
and replies follow the note through every rename. The address of a page is `plan/checkout.html` in the project's
`.kulmine/pages/`, `@local/plan/checkout.html` in its `.kulmine/local/`, either one after `@<project>/` in another project,
and `@kb/<id>.html` in the KB.

A screen of the app that takes comments has a store too, `@screen/<name>`, shared by every project because the screen
shows kulmine itself. The store goes by that address, so comments survive an update that moves kulmine's files.

The pages themselves stay on the computer that made them: in a cloud session their stores are there without them.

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
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple, Optional

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "hooks")]
import records  # noqa: E402
import settings  # noqa: E402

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
# The files of the app's own folder that are records of the user, each with its fields that hold a path, by collection.
PATH_FIELDS_BY_RECORD = {"corrections.json": {"changes": ("project", "place")}, "session-comments.json": {"comments": ("project",)}}
# The list of the worktrees with a page's store, by the key of their project and their name.
WORKTREES = "page-worktrees.json"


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


def with_paths(name: str, content: dict, translate: Callable[[str], str]) -> dict:
    """The content of a record of the user with each of its paths translated."""
    fields_by_collection = PATH_FIELDS_BY_RECORD[name]
    return {collection: {entry_id: {field: translate(entry[field]) if field in fields_by_collection[collection] else entry[field]
                                    for field in entry} for entry_id, entry in entries.items()}
            if collection in fields_by_collection else entries for collection, entries in content.items()}


def record_file(name: str) -> Optional[Path]:
    """The file of the KB with this record of the user, with the content the app's own folder had; None without a KB."""
    folder = records.folder()
    if folder is None:
        return None
    is_moved = move_into(HOME / name, folder / name, lambda content: with_paths(name, content, records.portable))
    return folder / name if is_moved else None


def move_into(file: Path, record: Path, translate: Callable[[dict], dict]) -> bool:
    """Move a file of the app's own folder into the KB, where another computer may have written the same record. False when a
    sandbox closes the KB to this program: the file then stays in use, and the next program moves it."""
    if not file.is_file():
        return True
    try:
        with records.LOCK:
            if content := records.read(file):
                joined = records.merged({}, records.read(record), translate(content))
                records.write(record, records.text_of(joined))
                if records.read(record) != joined:
                    return False
                records.keep_original(HOME, file)
    except OSError:
        return False
    return True


def stored_record(name: str) -> dict:
    """A record of the user, with the paths of this computer; {} before its first writing."""
    file = record_file(name)
    return stored_json(name) if file is None else with_paths(name, records.read(file), records.on_this_computer)


@contextmanager
def changed_record(name: str, completed: Callable[[dict], dict]) -> Iterator[dict]:
    """`changed_json` for a record of the user."""
    file = record_file(name)
    if file is None:
        with changed_json(name, completed) as content:
            yield content
        return
    with records.LOCK:
        content = completed(with_paths(name, records.read(file), records.on_this_computer))
        yield content
        records.write(file, records.text_of(with_paths(name, content, records.portable)))


def project_of_page(page: str) -> str:
    """The root of the project that holds the page at this absolute path; "" for a file outside the pages of a project."""
    for folder in FOLDER_BY_PREFIX.values():
        root, separator, _ = page.partition(f"/{folder}/")
        if separator:
            return root
    return ""


def store_file(identity: str) -> Path:
    return HOME / "page-data" / (hashlib.sha256(identity.encode()).hexdigest()[:24] + ".json")


class Place(NamedTuple):
    """The place of a page's store: its old file in the app's own folder, its file in the KB, None without a KB, and the parts
    of the store that name the page there."""

    old_file: Path
    record: Optional[Path]
    names: dict[str, str]


def place_of_store(page: Path) -> Place:
    """Where the store of the page at absolute path `page` goes: by its project and its address for a page of a project, by its
    id for one kept in the KB, by its address for a screen of the app."""
    folder = records.folder()
    for address, screen in SCREEN_BY_ADDRESS.items():
        if page == screen:
            name = address.removeprefix("@screen/")
            return Place(store_file(address), folder and folder / "screens" / f"{name}.json", {"screen": address})
    root = project_of_page(str(page))
    if root:
        address, project_folder = address_of(Path(root), page), records.project_folder(Path(root))
        if address is None or project_folder is None:
            return Place(store_file(str(page)), None, {})
        names = {"project": records.project_key(Path(root)), "address": address}
        # A worktree may have another page at the same address.
        if records.main_folder(Path(root)) != Path(root):
            names["worktree"] = Path(root).name
            project_folder = project_folder / "worktrees" / Path(root).name
        return Place(store_file(str(page)), project_folder / "pages" / f"{address}.json", names)
    if note_id := id_in(page):
        return place_of_note_store(note_id)
    return Place(store_file(str(page)), None, {})


def place_of_note_store(note_id: str) -> Place:
    folder = records.folder()
    return Place(store_file(f"id:{note_id}"), folder and folder / "notes" / "pages" / f"{note_id}.json", {"note": note_id})


def file_of(place: Place) -> Path:
    """The file with the store at a place. One of before the KB moves there first."""
    if place.record is None:
        return place.old_file
    is_moved = move_into(place.old_file, place.record,
                         lambda stored: {**place.names, "collections": stored.get("collections") or {}})
    return place.record if is_moved else place.old_file


def id_in(page: Path) -> str:
    import note_text  # noqa: PLC0415

    try:
        return note_text.id_of(page.name, page.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""


def read(page: Path) -> dict:
    return records.read(file_of(place_of_store(page))).get("collections") or {}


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
    place = place_of_store(page)
    if "worktree" in place.names and place.record:
        with changed_json(WORKTREES) as root_by_worktree:
            root_by_worktree[f"{place.names['project']}/{place.names['worktree']}"] = project_of_page(str(page))
    return write_store(file_of(place), place.names if place.record else {"page": str(page)}, collection, doc_id, operation, doc)


def write_store(file: Path, names: dict[str, str], collection: str, doc_id: str | None, operation: str, doc) -> str:
    """`write` for the store in a file, with the parts that name its page."""
    with records.LOCK:
        stored = records.read(file)
        collections = stored.get("collections") or {}
        doc_id = apply(collections, collection, doc_id, operation, doc)
        records.write(file, records.text_of({**stored, **names, "collections": collections}))
    return doc_id


def mark_deleted(page: Path, is_deleted: bool) -> None:
    """Note in the store that the user deleted the page, or put it back: another computer never had it, and tells the two apart
    by this mark."""
    place = place_of_store(page)
    if place.record is None:
        return
    with records.LOCK:
        file = file_of(place)
        if stored := records.read(file):
            stored.pop("is_page_deleted", None)
            records.write(file, records.text_of({**stored, **({"is_page_deleted": True} if is_deleted else {})}))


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


class Store(NamedTuple):
    """The store of a page. `page` is the page's file, which may be missing, or its address on another computer."""

    file: Path
    page: Path
    names: dict[str, str]
    collections: dict[str, dict]
    is_page_deleted: bool


def stores() -> Iterator[Store]:
    """The store of every page this computer knows, in the KB and in the app's own folder."""
    page_by_note = {id_in(page): page for page in kept_pages()}
    folder = records.folder()
    old_files = {store_file(address): screen for address, screen in SCREEN_BY_ADDRESS.items()}
    old_files |= {store_file(f"id:{note_id}"): page for note_id, page in page_by_note.items()}
    for file in sorted((HOME / "page-data").glob("*.json")):
        stored = records.read(file)
        # A page kept in the KB and a screen of the app may have another path since their last comment.
        page = old_files.get(file, Path(stored.get("page") or ""))
        if not (folder and page.is_file() and (place := place_of_store(page)).record and file_of(place) == place.record):
            yield Store(file, page, {}, stored.get("collections") or {}, False)
    root_by_worktree = stored_json(WORKTREES)
    root_by_key: dict[str, Optional[Path]] = {}
    for part in ("projects", "notes/pages", "screens") if folder else ():
        for file in sorted((folder / part).rglob("*.json")):
            stored = records.read(file)
            if "collections" not in stored:
                continue
            # A page moved to the KB keeps in its store the names it had in its project: its folder there says the present one.
            names = {name: str(stored[name]) for name in ("project", "address", "worktree") if name in stored} \
                if part == "projects" else {"note": file.stem} if part == "notes/pages" else {"screen": f"@screen/{file.stem}"}
            if part == "projects":
                key = names["project"]
                if key not in root_by_key:
                    root_by_key[key] = records.root_of(key)
                worktree = names.get("worktree")
                root = Path(root_by_worktree.get(f"{key}/{worktree}") or "") if worktree else root_by_key[key]
                page = root and place_of(root, names["address"]) or Path(f"@project:{key}:{names['address']}")
            else:
                page = SCREEN_BY_ADDRESS.get(names.get("screen", "")) or page_by_note.get(names.get("note", "")) or Path(
                    f"@kb/{names.get('note')}.html")
            yield Store(file, page, names, stored["collections"], bool(stored.get("is_page_deleted")))


def comment_threads(every_thread: bool = False) -> list[dict]:
    """The comment threads on every page, oldest first: by default only the ones whose last turn is not the agent's. A page
    whose file is gone is skipped, except in a cloud session, which never has the pages: there the thread says so."""
    threads = []
    for store in stores():
        is_absent = not store.page.is_file()
        if is_absent and (not settings.is_cloud_session() or store.is_page_deleted or not store.names):
            continue
        for comment_id, comment in (store.collections.get("comments") or {}).items():
            turns = thread(store.collections, comment_id)
            if every_thread or turns[-1]["role"] != "agent":
                threads.append({"page": str(store.page), "comment": comment_id, "quote": comment.get("quote", ""),
                                "occurrence": comment.get("nth", 0) + 1,
                                "section": comment.get("section") or comment.get("msg") or "", "thread": turns,
                                **({"is_page_absent": True} if is_absent else {})})
    return sorted(threads, key=lambda found: str(found["thread"][0]["at"]))


def answer(comment_id: str, reply: dict) -> bool:
    """Write the agent's reply in the thread of a comment, and return whether the comment exists."""
    for store in stores():
        if comment_id in (store.collections.get("comments") or {}):
            write_store(store.file, {}, "replies", None, "add", reply)
            return True
    return False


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
    """The projects of this computer with a kulmine page: the ones the web app served, and the ones of the saved
    comments and replies."""
    roots = {Path(root) for root in stored_json("projects.json").get("roots") or []}
    roots |= {Path(root) for store in stores() if (root := project_of_page(str(store.page)))}
    return sorted((root for root in roots if any((root / folder).is_dir() for folder in FOLDER_BY_PREFIX.values())),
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
    if page.suffix != ".html" or not page.is_file() and not read(page):
        parser.error(f"{options.file} is not a page file, and has no comment or reply")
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
