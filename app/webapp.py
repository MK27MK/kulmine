#!/usr/bin/env python3
"""Serve kulmine's web app for a project: the Pages screen, the review of the project context, its
glossary and markdown files, at `/context`, the user's knowledge base (KB) at `/kb` beside the agent's version of it, the
layers of kulmine and the moments of a session in which each part acts at `/architecture`, with the switch of each part, the parts
to set up, and the project's harness files to manage each at its place. A dock at the bottom of each
screen (`nav.js`) leads to the other screens, and a sidebar (`projects.js`) to the user's other projects. Each project has
its own server.

`webapp.py [open] [SCREEN] [--root DIR] [--open | --no-open]` starts the server of the git repository around DIR (the
current directory by default) in the background, or finds the one already running, and prints its address. It also opens
the address with `--open`, and by default at a terminal: in kulmine's desktop app when that app is installed
(`desktop.py`), otherwise in the browser. Running servers are recorded under `$KULMINE_APP_HOME`, by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`, and stop after 30 minutes
unused. One that loaded other code, as before an update of kulmine, or other environment switches gives its place to a new
one. A server first tries a port derived from its repository, so a page's address stays the same after a restart.
The user's saves on a page (its reply, its comments, their marks for later) go through `/api/page-data` into
`page_data.py`'s store; the KB's routes are in `kb_api.py`, its backup and upkeep in `kb_backup.py`, and the routes that set
up kulmine in `setup_api.py`.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import http.server
import json
import mimetypes
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
for scripts in (HERE, PLUGIN / "hooks", PLUGIN / "skills" / "self-improvement" / "instructing-agents" / "scripts",
                PLUGIN / "skills" / "domain-modeling" / "scripts"):
    sys.path.insert(0, str(scripts))
import ai_copy  # noqa: E402
import approvals  # noqa: E402
import architecture  # noqa: E402
import corrections  # noqa: E402
import desktop  # noqa: E402
import glossary  # noqa: E402
import page_data  # noqa: E402
import projects  # noqa: E402
import review  # noqa: E402
import settings  # noqa: E402
import switches  # noqa: E402
import text_search  # noqa: E402
import kb  # noqa: E402
import kb_api  # noqa: E402
import kb_backup  # noqa: E402
import setup_api  # noqa: E402

SERVERS = page_data.HOME / "servers"
IDLE_SECONDS = 30 * 60
HEADER = glossary.HEADER
TITLE = page_data.TITLE
# The collection of a page's store with its pin on the Pages screen.
PINNED = "pinned"
CODE_FOLDERS = ("app", "hooks", "skills")
# The first port a project's server tries, derived from its root so a page's address survives a restart.
PORTS = range(41000, 49000)
SCREENS = {"/": HERE / "pages.html", "/context": HERE / "context.html", "/kb": HERE / "kb.html",
           "/architecture": HERE / "architecture.html"}
# Screens that joined another one or changed name. A browser adds to the new address the `#` of the old one, such as the form in
# `/settings#linear`, only where the new address has none: `architecture_screen.js` reads `?setup`.
NEW_PATH_BY_OLD_PATH = {"/review": "/context", "/glossary": "/context#GLOSSARY.md", "/vault": "/kb",
                        "/flow": "/architecture#flow", "/settings": "/architecture?setup"}
SCRIPTS = ("/nav.js", "/projects.js", "/updates.js", "/workspace.js", "/tree.js", "/context_screen.js", "/context_file.js", "/context_glossary.js", "/context_part.js",
           "/context_pane.js", "/context_tree.js", "/file_tree.js", "/file_list.js", "/context_gutter.js", "/changes.js", "/context_search.js", "/context_comments.js",
           "/architecture_screen.js", "/architecture_state.js", "/architecture_rows.js", "/architecture_rules.js", "/architecture_plates.js",
           "/architecture_drawings.js", "/architecture_motion.js", "/architecture_tip.js", "/architecture_files.js", "/architecture_rooms.js", "/architecture_switches.js",
           "/architecture_setup.js",
           "/terms.js", "/note_preview.js", "/note_editor.js", "/folder_picker.js", "/kb_screen.js",
           "/kb_tree.js", "/kb_tiles.js", "/vendor/dragon.js", "/kb_note.js", "/kb_steps.js", "/text_search.js", "/kb_comments.js", "/kb_settings.js", "/latex_snippets.js",
           "/page_tools.js", "/shared.js", "/passages.js", "/formula_text.js", "/reason_menu.js", "/page_markdown.js", "/comments.js", "/later.js",
           "/page_store.js", "/selection_toolbar.js", "/actions.js", "/note_lines.js", "/note_document.js", "/note_changes.js",
           "/note_drawing.js", "/note_html.js", "/note_links.js", "/note_folds.js", "/note_find.js", "/note_passages.js", "/note_comments.js",
           "/forms.js", "/setup_list.js", "/setup_forms.js")
STYLES = ("/workspace.css", "/context.css", "/architecture.css", "/vendor/dragon.css")
# Every page served under /pages/ gets kulmine's tools, so a page stamped before they existed takes them too. The script
# keeps the room of their bar above the body from the start, so that the page never moves under the reader. A page shown
# inside another, like a thumbnail on the Pages screen, loads none of them.
TOOLS_TAG = b"""<script>if (window.self === window.top) {
  const root = document.documentElement;
  root.style.paddingTop = `calc(${getComputedStyle(root).paddingTop} + 48px)`;
  addEventListener("DOMContentLoaded", () => import("/page_tools.js"));
}</script>"""
BODY_TAG = re.compile(rb"<body[^>]*>", re.I)
# The page types that changed name: a page in the old folder keeps its address and shows among those of the new type.
TYPE_BY_OLD_TYPE = {"domain-expansion": "self-improvement"}


def loaded_version() -> str:
    """What a running server must have in common with the command that finds it: kulmine's code and the switches of the
    environment, which a server reads once."""
    code = sorted((str(file), file.stat().st_mtime_ns) for folder in CODE_FOLDERS for file in (PLUGIN / folder).rglob("*.py"))
    return hashlib.sha256(json.dumps([code, switches.switched_off_keys()]).encode()).hexdigest()[:16]


VERSION = loaded_version()


def web_app_version() -> str | None:
    """The version of the code a screen runs: the server's, and the scripts, styles and screens it reads from the disk. None
    when the server is older than its code on the disk, because the new screens need the new server. A screen that finds
    another version loads itself again (`updates.js`)."""
    if VERSION != loaded_version():
        return None
    files = sorted((file.name, file.stat().st_mtime_ns) for file in HERE.iterdir() if file.suffix in (".js", ".css", ".html"))
    return hashlib.sha256(json.dumps([VERSION, files]).encode()).hexdigest()[:16]


def with_tools(html: bytes) -> bytes:
    """The page with kulmine's tools at the start of its body, or at the end of the file when it has no body tag."""
    body_tag = BODY_TAG.search(html, max(0, html.lower().find(b"</head>")))
    start = body_tag.end() if body_tag else len(html)
    return html[:start] + TOOLS_TAG + html[start:]


def with_projects(screen: bytes, root: Path) -> bytes:
    """The screen with the user's projects in its `<head>`, so that the sidebar is there from the first frame."""
    # A `<` in a folder's name could close the script.
    projects_json = json.dumps(projects.snapshot(root)).replace("<", "\\u003c")
    return screen.replace(b"</head>", f"<script>window.kulmineProjects = {projects_json}</script>\n</head>".encode(), 1)


def pages(root: Path) -> list[dict]:
    """The project's kulmine pages in `.kulmine/pages/` and `.kulmine/local/`, the newest first, each with its address as
    `path`."""
    found = []
    for prefix, pages_folder in page_data.FOLDER_BY_PREFIX.items():
        for page in (root / pages_folder).rglob("*.html"):
            relative = page.relative_to(root / pages_folder)
            if page_data.is_beside_a_page(relative.as_posix()):
                continue
            head = page.read_text(encoding="utf-8", errors="replace")[:4000]
            title = TITLE.search(head)
            folder = relative.parts[0] if len(relative.parts) > 1 else ""
            found.append({"path": prefix + str(relative), "type": TYPE_BY_OLD_TYPE.get(folder, folder),
                          "title": html.unescape(" ".join(title[1].split())) if title else page.stem,
                          "modified": page.stat().st_mtime})
    return sorted(found, key=lambda page: -page["modified"])


def project_image(root: Path, address: str) -> Path | None:
    """The image a markdown file of the project shows, from its path relative to the root; None for any other file. Only an
    image git tracks or would track counts, so an ignored file, which may hold a secret, stays out."""
    try:
        project_root = root.resolve()
        image = (project_root / address.lstrip("/")).resolve()
        if image.suffix.casefold() not in kb.MIME_TYPE_BY_SUFFIX or not image.is_relative_to(project_root) or not image.is_file():
            return None
        path_in_project = image.relative_to(project_root)
        if {".git", ".kulmine"} & {part.casefold() for part in path_in_project.parts}:
            return None
        trackable_paths = subprocess.run(["git", "-C", str(project_root), "--literal-pathspecs", "ls-files", "-co", "--exclude-standard", "--",
                                          str(path_in_project)], capture_output=True, check=True, timeout=20).stdout
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return None
    return image if trackable_paths.strip() else None


def pages_on_screen(root: Path) -> list[dict]:
    """The pages in the order of the Pages screen: the ones the user pinned (`is_pinned`) before the others, each group the newest first."""
    listed_pages = [{**page, "is_pinned": bool(page_data.read(page_data.page_file(root, page["path"])).get(PINNED))} for page in pages(root)]
    return sorted(listed_pages, key=lambda page: not page["is_pinned"])


def pin_page(page: Path, is_pinned: bool) -> None:
    """Pin or unpin the page. The pin is in the page's store, so it outlives a new version, a new title and a stay in the trash."""
    page_data.write(page, PINNED, "page", "set" if is_pinned else "delete", {})


def marked_pages(root: Path) -> list[dict]:
    """The project's pages with passages the user marked for later, each with its `marks` by id."""
    marked = []
    for page in pages(root):
        marks = page_data.read(page_data.page_file(root, page["path"])).get("later")
        if marks:
            marked.append({**page, "marks": marks})
    return marked


def trash_folder(root: Path) -> Path:
    """Where the pages deleted from the Pages screen wait for an undo: in the app's home, out of the project and its git."""
    return page_data.HOME / "trash" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]


def rename_page(page: Path, title: str) -> None:
    """Give the page a new `<title>`, the name the Pages screen shows, and keep its date so it keeps its place."""
    title = " ".join(title.split())
    if not title:
        raise ValueError("Type a name.")
    times = page.stat()
    text = page.read_text(encoding="utf-8")
    escaped = html.escape(title, quote=False)
    if TITLE.search(text):
        text = TITLE.sub(lambda _: f"<title>{escaped}</title>", text, count=1)
    else:
        text = re.sub(r"<head[^>]*>", lambda head: f"{head[0]}\n<title>{escaped}</title>", text, count=1, flags=re.I)
    page.write_text(text, encoding="utf-8")
    os.utime(page, (times.st_atime, times.st_mtime))


def delete_page(root: Path, page: Path) -> None:
    """Move the page to the trash, where `restore_page` finds it again."""
    trashed_page = trash_folder(root) / (page_data.address_of(root, page) or page.name)
    trashed_page.parent.mkdir(parents=True, exist_ok=True)
    page_data.mark_deleted(page, True)
    shutil.move(page, trashed_page)


def delete_context_file(root: Path, relative: str) -> str:
    """Move a markdown file under review to the trash, where `restore_context_file` finds it again, and return its text."""
    if relative not in approvals.context_files(root):
        raise ValueError(f"{relative} is no longer in the project. Reload the page.")
    trashed_file = trash_folder(root) / "context" / relative
    trashed_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(root / relative, trashed_file)
    return trashed_file.read_text(encoding="utf-8", errors="replace")


def restore_context_file(root: Path, relative: str) -> str:
    """Put a deleted context file back where it was and return its text."""
    trash = (trash_folder(root) / "context").resolve()
    trashed_file = (trash / relative).resolve()
    context_file = (root / relative).resolve()
    if (not approvals.is_context(relative) or not trashed_file.is_file() or not trashed_file.is_relative_to(trash)
            or not context_file.is_relative_to(root.resolve())):
        raise ValueError("The deleted file is no longer in the trash.")
    if context_file.exists():
        raise ValueError(f"{relative} already exists. Rename or move it, then undo again.")
    context_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(trashed_file, context_file)
    return context_file.read_text(encoding="utf-8", errors="replace")


def restore_page(root: Path, address: str) -> Path:
    """Put a deleted page back where it was and return its path."""
    trash = trash_folder(root).resolve()
    trashed_page = (trash / address).resolve()
    page = page_data.place_of(root, address)
    if page is None or not trashed_page.is_file() or not trashed_page.is_relative_to(trash):
        raise ValueError("The deleted page is no longer in the trash.")
    if page.exists():
        raise ValueError(f"{page.name} already exists. Rename or move the file, then undo again.")
    page.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(trashed_page, page)
    page_data.mark_deleted(page, False)
    return page


class Handler(setup_api.SetupRoutes, kb_api.KBRoutes, review.Handler):
    """The handler of the review API, with the app's screens and the pages, page data, setup and KB API on top."""

    pages_of = staticmethod(pages)

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if not self.local():
            return self.send(403, b"forbidden", "text/plain")
        self.last_seen[0] = time.time()
        if path == "/api/ping":
            return self.json(200, {"root": str(self.store.root), "pid": os.getpid(), "version": VERSION,
                                   "web_app": web_app_version()})
        if path in SCREENS:
            return self.send(200, with_projects(SCREENS[path].read_bytes(), self.store.root), "text/html")
        if path in NEW_PATH_BY_OLD_PATH:
            return self.redirect(NEW_PATH_BY_OLD_PATH[path])
        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        if path in SCRIPTS:
            return self.send(200, (HERE / path.removeprefix("/")).read_bytes(), "text/javascript")
        if path in STYLES:
            return self.send(200, (HERE / path.removeprefix("/")).read_bytes(), "text/css")
        if path == "/api/pages":
            return self.json(200, {"project": self.store.root.name, "pages": pages_on_screen(self.store.root)})
        if path == "/api/review/search-text":
            asked = urllib.parse.parse_qs(query)
            return self.json(200, text_search.search_review(self.store, asked.get("q", [""])[0], asked.get("side") == ["harness"]))
        if path == "/api/projects":
            return self.json(200, projects.snapshot(self.store.root))
        if path == "/api/marks":
            return self.json(200, {"pages": marked_pages(self.store.root)})
        if path.startswith("/pages/"):
            address = urllib.parse.unquote(path.removeprefix("/pages/"))
            if file := page_data.file_beside_page(self.store.root, address):
                return self.send(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            page = page_data.page_file(self.store.root, address)
            if page is None and (note_id := page_data.kept_id(self.store.root, address)):
                # The page moved to the user's KB.
                return self.redirect(f"/pages/@kb/{note_id}.html")
            if page is None:
                return self.send(404, b"not found", "text/plain")
            return self.send(200, with_tools(page.read_bytes()), "text/html")
        if path == "/api/page-data":
            page = page_data.stored_at(self.store.root, urllib.parse.parse_qs(query).get("page", [""])[0])
            if page is None:
                return self.json(404, {"error": "This page no longer exists."})
            return self.json(200, {"collections": page_data.read(page), "file": page.as_uri()})
        if path == "/api/architecture":
            return self.json(200, self.architecture_map())
        if path == "/api/context/image":
            image_file = project_image(self.store.root, urllib.parse.parse_qs(query).get("path", [""])[0])
            if image_file is None:
                # A file often shows an image the project lacks: with 204 the page shows its description and the console stays clean.
                return self.send(204, b"", "text/plain")
            return self.send_sandboxed_file(image_file, kb.MIME_TYPE_BY_SUFFIX[image_file.suffix.casefold()])
        if path == "/api/kb":
            return self.json(200, kb.snapshot())
        if not self.get_setup(path) and not self.get_kb(path, query):
            super().do_GET()

    def redirect(self, address: str) -> None:
        self.send_response(302)
        self.send_header("Location", address)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:
        if self.path == "/api/page-data":
            return self.save_page_data()
        if self.path.startswith("/api/pages/"):
            return self.change_page()
        if self.path in ("/api/context/delete", "/api/context/restore"):
            return self.change_context_file()
        if self.path.startswith("/api/projects/"):
            return self.change_projects()
        if self.path == "/api/corrections/explain":
            return self.explain_correction()
        if self.path == "/api/switches":
            return self.change_switches()
        if self.path.startswith(f"{setup_api.PREFIX}/"):
            form = self.posted(HEADER)
            return None if form is None else self.post_setup(self.path, form)
        if self.path == "/api/stop":
            return self.stop()
        if not self.path.startswith("/api/kb/"):
            return super().do_POST()
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            if self.path == "/api/kb/terms" and kb.connected() is None:
                # No KB is a normal state: the page keeps the agent's proposals and says how to save them.
                return self.json(200, {"kb": None, "terms": []})
            if (connection := self.post_kb_connection(self.path, body)) is not None:
                return self.send_json_text(connection)
            connected_kb = kb.connected()
            if connected_kb is None:
                raise kb.Invalid("No KB connected. Connect one on the KB screen.")
            if self.path == "/api/kb/terms":
                return self.json(200, {"kb": str(connected_kb), "name": connected_kb.name,
                                       "folders": kb.readable_folders(connected_kb),
                                       "terms": kb.term_notes(connected_kb, body.get("terms") or [])})
            if self.path == "/api/kb/link":
                return self.json(200, kb.follow_link(connected_kb, str(body.get("target") or ""),
                                                     str(body.get("note") or "")))
            if self.path == "/api/kb/note":
                return self.json(200, kb.save_note(connected_kb, body.get("path") or "", self.note_content(body),
                                                   body.get("base"), str(body.get("from") or "")))
            if (kb_reply := self.post_kb(self.path, body)) is not None:
                return self.send_json_text(kb_reply)
            if self.path != "/api/kb/excluded":
                return self.send(404, b"not found", "text/plain")
            kb.save_excluded(connected_kb, [str(folder) for folder in body.get("folders") or []])
        except kb.Changed as error:
            return self.json(409, {"error": str(error)})
        except (kb.Invalid, ai_copy.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, kb.snapshot())

    def change_page(self) -> None:
        """Renames, deletes, restores or pins a page of the Pages screen: `{path, title, is_pinned}`, answered with the
        project's pages and the id of the correction the change makes, empty for a pin."""
        body = self.posted(HEADER)
        if body is None:
            return
        root, correction_id = self.store.root, ""
        try:
            relative = str(body.get("path") or "")
            if self.path == "/api/pages/restore":
                page = restore_page(root, relative)
                corrections.record(root, page, corrections.TITLE, "", page_data.title_of(page))
            else:
                page = page_data.page_file(root, relative)
                if page is None:
                    return self.json(404, {"error": "This page no longer exists. Reload the page."})
                if self.path == "/api/pages/pin":
                    pin_page(page, body.get("is_pinned") is True)
                    return self.json(200, {"project": root.name, "pages": pages_on_screen(root), "correction": ""})
                old_title, new_title = page_data.title_of(page), ""
                if self.path == "/api/pages/rename":
                    rename_page(page, str(body.get("title") or ""))
                    new_title = page_data.title_of(page)
                elif self.path == "/api/pages/delete":
                    delete_page(root, page)
                else:
                    return self.send(404, b"not found", "text/plain")
                correction_id = corrections.record(root, page, corrections.TITLE, old_title, new_title)
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"project": root.name, "pages": pages_on_screen(root), "correction": correction_id})

    def explain_correction(self) -> None:
        """Keeps the user's reason for a change they made to the agent's work: `{id, reason}`."""
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            corrections.explain(str(body.get("id") or ""), str(body.get("reason") or ""))
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {})

    def change_context_file(self) -> None:
        """Deletes or restores a markdown file under review: `{path}`, answered with the files to review and the id of the
        correction the change makes."""
        body = self.posted(HEADER)
        if body is None:
            return
        root = self.store.root
        try:
            relative, deleted_text, restored_text = str(body.get("path") or ""), "", ""
            if self.path == "/api/context/delete":
                deleted_text = delete_context_file(root, relative)
            else:
                restored_text = restore_context_file(root, relative)
            correction_id = corrections.record(root, root / relative, "", deleted_text, restored_text)
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"project": root.name, "version": review.version(self.store), "files": self.store.summary(),
                        "correction": correction_id})

    def architecture_map(self) -> dict:
        """The map of kulmine for the project. `problem` is the reason its configuration file can't be read, while the hooks take
        every default."""
        root, problem = self.store.root, ""
        try:
            settings.read_config(root)
        except settings.Invalid as error:
            problem = str(error)
        return {"project": settings.project_name(root), "problem": problem, **architecture.snapshot(root)}

    def change_switches(self) -> None:
        """Changes the project's choices: `{key, is_on}` turns a switch of kulmine on or off, `{setting, option}` picks the option of
        a part, and `{choices}` puts back the ones an undo restores. Answers with the new map, and with the replaced choices as
        `earlier`."""
        body = self.posted(HEADER)
        if body is None:
            return
        root = self.store.root
        try:
            with self.setup_lock:
                if isinstance(body.get("choices"), dict):
                    earlier = switches.put_back(root, body["choices"])
                elif "setting" in body:
                    earlier = settings.choose(root, str(body["setting"]), str(body.get("option") or ""))
                else:
                    earlier = switches.turn(root, str(body.get("key") or ""), bool(body.get("is_on")))
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"earlier": earlier, "map": self.architecture_map()})

    def change_projects(self) -> None:
        """Adds the project around `{path}`, or removes or opens the project `{root}`. Answers with the projects, plus the
        folder of the project it added in `added`, or the address of the project it opened in `url`."""
        body = self.posted(HEADER)
        if body is None:
            return
        changed_project = {}
        try:
            if self.path == "/api/projects/add":
                changed_project["added"] = str(projects.add(str(body.get("path") or "")))
            elif self.path == "/api/projects/remove":
                projects.remove(Path(str(body.get("root") or "")))
            elif self.path == "/api/projects/open":
                project = Path(str(body.get("root") or ""))
                if project not in projects.listed():
                    raise projects.Invalid(f"{project} is not among the projects")
                changed_project["url"] = address(project)
            else:
                return self.send(404, b"not found", "text/plain")
        except (projects.Invalid, NotStarted, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {**projects.snapshot(self.store.root), **changed_project})

    def stop(self) -> None:
        """Ends the server, for the next `open` to start one with the code and the environment of now."""
        if self.posted(HEADER) is not None:
            self.json(200, {})
            threading.Thread(target=self.server.shutdown).start()

    def save_page_data(self) -> None:
        """One write to a page's store: `{page, collection, operation, id, doc}`, answered with the whole store."""
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            page = page_data.stored_at(self.store.root, str(body.get("page") or ""))
            if page is None:
                return self.json(404, {"error": "This page no longer exists."})
            doc_id = page_data.write(page, body.get("collection"), body.get("id"), body.get("operation") or "set",
                                     body.get("doc"))
        except (page_data.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"id": doc_id, "collections": page_data.read(page)})


# ---------------------------------------------------------------------------------------------------------------------
# One background server per repository, found again by the next `open`.

def record(root: Path) -> Path:
    return SERVERS / (hashlib.sha256(str(root).encode()).hexdigest()[:16] + ".json")


def running(root: Path) -> dict | None:
    """The server running for `root`, as its ping describes it and with its `url`, or None."""
    try:
        url = json.loads(record(root).read_text())["url"]
        with urllib.request.urlopen(url + "api/ping", timeout=2) as response:
            server = json.load(response)
        return {**server, "url": url} if server["root"] == str(root) else None
    except Exception:
        return None


def stop(server: dict) -> None:
    """Stop a running server and wait until its address is free for the next one."""
    request = urllib.request.Request(server["url"] + "api/stop", b"{}", {HEADER: "1"})
    try:
        try:
            urllib.request.urlopen(request, timeout=2).close()
        except urllib.error.HTTPError:
            os.kill(server["pid"], signal.SIGTERM)  # A server from before `/api/stop`.
        for _ in range(40):
            socket.create_connection(("127.0.0.1", urllib.parse.urlsplit(server["url"]).port), timeout=1).close()
            time.sleep(0.05)
    except OSError:
        pass


def preferred_port(root: Path) -> int:
    return PORTS[int(hashlib.sha256(str(root).encode()).hexdigest(), 16) % len(PORTS)]


def serve(root: Path, port: int | None) -> None:
    Handler.project = glossary.Project(root)
    Handler.store = approvals.Store(root)
    projects.remember(root)
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", preferred_port(root) if port is None else port), Handler)
    except OSError:
        if port is not None:
            raise
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    SERVERS.mkdir(parents=True, exist_ok=True)
    record(root).write_text(json.dumps({"url": url, "pid": os.getpid(), "root": str(root)}))
    print(url, flush=True)
    # The parent reads stdout only until the address arrives; later output would go to a closed pipe.
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    os.dup2(quiet, 2)

    def watch() -> None:
        while time.time() - Handler.last_seen[0] < IDLE_SECONDS:
            time.sleep(30)
        server.shutdown()

    threading.Thread(target=watch, daemon=True).start()
    upkeep = kb_backup.Upkeep(kb_api.sides_of_connected_kb)
    upkeep.start()
    try:
        server.serve_forever()
        # The next server may take the port while the last backup reaches GitHub.
        server.server_close()
        upkeep.finish()
    finally:
        # A newer server may have written its own record since.
        if record(root).exists() and json.loads(record(root).read_text())["pid"] == os.getpid():
            record(root).unlink()


def again(root: Path) -> str:
    """The command that opens this project's web app."""
    return f"python3 {Path(__file__).resolve()} open --root {root}"


def failed(reason: str, is_for_person: bool) -> int:
    # A skill's `!` command that exits non-zero aborts the skill, so the agent would never read the reason; a person
    # who asked for the browser or sits at a terminal gets a failing exit code instead.
    print(f"Could not start kulmine's web app: {reason}")
    return 1 if is_for_person or sys.stdout.isatty() else 0


SCREEN_NAMES = {"": "Pages", "context": "Context", "kb": "KB", "architecture": "Architecture"}
# The screens that joined another one, by the name they had.
SCREEN_BY_OLD_NAME = {"review": "context", "glossary": "context#GLOSSARY.md", "vault": "kb", "flow": "architecture#flow",
                      "settings": "architecture#setup"}


def current_screen(screen: str) -> str:
    """The screen of an address, which may name one by its old name: `settings#linear` is a form of the setup."""
    name, _, place = screen.partition("#")
    return f"{SCREEN_BY_OLD_NAME[name]}/{place}" if name == "settings" and place else SCREEN_BY_OLD_NAME.get(screen, screen)


class NotStarted(Exception):
    """The reason why the server of a project gave no address."""


def address(root: Path) -> str:
    """The address of the server of `root`. A new server starts when none runs, or when the one that runs has other code or
    other switches."""
    server = running(root)
    # The version is read again here: a server that opens another project may be older than the code on the disk.
    if server and server.get("version") != loaded_version():
        stop(server)
        server = None
    if server:
        return server["url"]
    try:
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        probe.close()
    except OSError as error:
        if os.environ.get("CLAUDECODE"):
            raise NotStarted(f"binding a local port failed ({error}). Claude Code's sandbox blocks this unless "
                             "sandbox.network.allowLocalBinding is true; run this command outside the sandbox: "
                             f"{again(root)}") from error
        raise NotStarted(f"this machine refused a port on 127.0.0.1 ({error}); a firewall or a security tool may "
                         "block local servers") from error
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_serve", "--root", str(root)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             start_new_session=True, text=True)
    url = (child.stdout.readline() if child.stdout else "").strip()
    if not url:
        reason = (child.stderr.read() if child.stderr else "").strip().splitlines()
        raise NotStarted(f"the server exited before giving an address ({reason[-1] if reason else 'no output'}); "
                         f"run {again(root)} again, or python3 {Path(__file__).resolve()} _serve --root {root} to see it fail")
    for pipe in (child.stdout, child.stderr):
        if pipe:
            pipe.close()
    return url


def show(url: str) -> bool:
    """Open an address of the app for the user: in the desktop app when that app is installed, otherwise in the browser. A
    user who sets `$BROWSER` gets that browser."""
    if not os.environ.get("BROWSER") and desktop.show(url):
        return True
    import webbrowser
    return webbrowser.open(url)


def start(root: Path, screen: str = "", open_browser: bool = False, other_screens: tuple[str, ...] = ()) -> int:
    """Start or find the server of `root` and print the address of `screen`: a name in `SCREEN_NAMES`, with the open file
    after it, an old name, or a page's path. The addresses of the `other_screens` follow."""
    screen = current_screen(screen)
    try:
        url = address(root)
    except NotStarted as error:
        return failed(str(error), open_browser)
    for shown_screen in (screen, *other_screens):
        print(f"{SCREEN_NAMES.get(re.split('[?#]', shown_screen)[0], 'Page')} of {root.name}: {url}{shown_screen}")
    if open_browser and not show(url + screen):
        print(f"No browser opened. Open this address yourself: {url}{screen}")
        return 1
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["_serve"]:
        serve(approvals.git_root(Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path.cwd()),
              int(argv[argv.index("--port") + 1]) if "--port" in argv else None)
        return 0
    if argv[:1] == ["open"]:
        argv = argv[1:]
    parser = argparse.ArgumentParser(prog="kulmine open", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("screen", nargs="?", default="",
                        help="the screen to open: context (the review of the project's docs), glossary (its first "
                             "entry), kb, architecture (kulmine's layers with their switches, and the project's harness "
                             "files), or the file of a page in .kulmine/pages or .kulmine/local (default: the Pages screen). A "
                             "name after `#` opens a view, as in 'architecture#setup' for the parts to set up, or a form, as in "
                             "'architecture#setup/linear'")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                        help="a folder of the repository (default: the current directory)")
    parser.add_argument("--open", action=argparse.BooleanOptionalAction, default=sys.stdout.isatty(),
                        help="open the address too, in the desktop app when that app is installed, otherwise in the "
                             "browser (default: only at a terminal)")
    options = parser.parse_args(argv)
    root = approvals.git_root(options.root)
    screen = options.screen
    if current_screen(screen).partition("#")[0] not in SCREEN_NAMES:
        page = Path(screen).resolve()
        page_address = page_data.address_of(root, page)
        if page.suffix != ".html" or not page.is_file() or page_address is None:
            folders = " or ".join(str(root / folder) for folder in page_data.FOLDER_BY_PREFIX.values())
            parser.error(f"{screen} is neither {', '.join(filter(None, SCREEN_NAMES))} nor a page in {folders}")
        screen = "pages/" + urllib.parse.quote(page_address, safe="/@")
    return start(root, screen, open_browser=options.open)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
