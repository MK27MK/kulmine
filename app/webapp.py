#!/usr/bin/env python3
"""Serve kulmine's web app for a project: the home page with the project's pages, the context at `/context` (the review
of the project's markdown files and the user's Obsidian vault), the glossary at `/glossary`, the layers of kulmine and the
moments of a session in which each part acts at `/architecture` and the parts the project turns on and off at `/settings`.

`webapp.py [open] [SCREEN] [--root DIR] [--no-open]` starts the server of the git repository around DIR (the current directory by
default) in the background, or finds the one already running, and prints its address. Running servers are recorded
under `$KULMINE_APP_HOME`, by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`, and stop after 30 minutes
unused. One that loaded other code, as before an update of kulmine, or other environment switches gives its place to a new
one. A server first tries a port derived from its repository, so a page's address stays the same after a restart.
The user's saves on a page (its reply, its comments, their marks for later) go through `/api/page-data` into
`page_data.py`'s store. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import http.server
import json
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
for scripts in (HERE, PLUGIN / "hooks", PLUGIN / "hooks" / "verify", PLUGIN / "skills" / "context-review" / "scripts",
                PLUGIN / "skills" / "domain-modeling" / "scripts"):
    sys.path.insert(0, str(scripts))
import ai_copy  # noqa: E402
import approvals  # noqa: E402
import architecture  # noqa: E402
import glossary  # noqa: E402
import page_data  # noqa: E402
import review  # noqa: E402
import settings  # noqa: E402
import vault  # noqa: E402
import verify_skill  # noqa: E402

SERVERS = page_data.HOME / "servers"
IDLE_SECONDS = 30 * 60
HEADER = "X-Kulmine-App"
PAGES = page_data.PAGES
TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
CODE_FOLDERS = ("app", "hooks", "skills")
# The first port a project's server tries, derived from its root so a page's address survives a restart.
PORTS = range(41000, 49000)
SCREENS = {"/": HERE / "home.html", "/context": review.PAGE, "/glossary": glossary.PAGE,
           "/architecture": HERE / "architecture.html", "/settings": HERE / "settings.html"}
# Screens that joined another one: the review and the vault are in Context, the flow is in Architecture.
NEW_PATH_BY_OLD_PATH = {"/review": "/context", "/vault": "/context#vault", "/flow": "/architecture#flow"}
SCRIPTS = ("/nav.js", "/terms.js", "/note_preview.js", "/note_editor.js", "/folder_picker.js", "/vault_panel.js",
           "/page_tools.js", "/shared.js", "/passages.js", "/page_markdown.js", "/comments.js", "/later.js")
# Every page served under /pages/ gets kulmine's tools, so a page stamped before they existed takes them too. The script
# keeps the room of their bar above the body from the start, so that the page never moves under the reader. A page shown
# inside another, like a thumbnail on the home page, loads none of them.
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
    switches = [(setting.key, settings.is_switched_off(setting)) for setting in settings.SETTINGS]
    return hashlib.sha256(json.dumps([code, switches]).encode()).hexdigest()[:16]


VERSION = loaded_version()


def with_tools(html: bytes) -> bytes:
    """The page with kulmine's tools at the start of its body, or at the end of the file when it has no body tag."""
    body_tag = BODY_TAG.search(html, max(0, html.lower().find(b"</head>")))
    start = body_tag.end() if body_tag else len(html)
    return html[:start] + TOOLS_TAG + html[start:]


def pages(root: Path) -> list[dict]:
    """The project's kulmine pages in `.kulmine/pages/`, the newest first."""
    found = []
    for page in (root / PAGES).rglob("*.html"):
        head = page.read_text(encoding="utf-8", errors="replace")[:4000]
        title = TITLE.search(head)
        relative = page.relative_to(root / PAGES)
        folder = relative.parts[0] if len(relative.parts) > 1 else ""
        found.append({"path": str(relative), "type": TYPE_BY_OLD_TYPE.get(folder, folder),
                      "title": html.unescape(" ".join(title[1].split())) if title else page.stem, "modified": page.stat().st_mtime})
    return sorted(found, key=lambda page: -page["modified"])


def marked_pages(root: Path) -> list[dict]:
    """The project's pages with passages the user marked for later, each with its `marks` by id."""
    marked = []
    for page in pages(root):
        marks = page_data.read(page_data.page_file(root, page["path"])).get("later")
        if marks:
            marked.append({**page, "marks": marks})
    return marked


def trash_folder(root: Path) -> Path:
    """Where the pages deleted from the home page wait for an undo: in the app's home, out of the project and its git."""
    return page_data.HOME / "trash" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]


def rename_page(page: Path, title: str) -> None:
    """Give the page a new `<title>`, the name the home page shows, and keep its date so it keeps its place."""
    title = " ".join(title.split())
    if not title:
        raise ValueError("a page needs a name")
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
    trashed_page = trash_folder(root) / page.relative_to((root / PAGES).resolve())
    trashed_page.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(page, trashed_page)


def delete_context_file(root: Path, relative: str) -> None:
    """Move a markdown file of the Context screen to the trash, where `restore_context_file` finds it again."""
    if relative not in approvals.context_files(root):
        raise ValueError(f"{relative} is not a context file of this project")
    trashed_file = trash_folder(root) / "context" / relative
    trashed_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(root / relative, trashed_file)


def restore_context_file(root: Path, relative: str) -> None:
    """Put a deleted context file back where it was."""
    trash = (trash_folder(root) / "context").resolve()
    trashed_file = (trash / relative).resolve()
    context_file = (root / relative).resolve()
    if (not approvals.is_context(relative) or not trashed_file.is_file() or not trashed_file.is_relative_to(trash)
            or not context_file.is_relative_to(root.resolve())):
        raise ValueError("no such file in the trash")
    if context_file.exists():
        raise ValueError("a file with this path exists again")
    context_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(trashed_file, context_file)


def restore_page(root: Path, relative: str) -> None:
    """Put a deleted page back where it was."""
    trash = trash_folder(root).resolve()
    trashed_page = (trash / relative).resolve()
    page = (root / PAGES / relative).resolve()
    if not trashed_page.is_file() or not trashed_page.is_relative_to(trash) or not page.is_relative_to((root / PAGES).resolve()):
        raise ValueError("no such page in the trash")
    if page.exists():
        raise ValueError("a page with this path exists again")
    page.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(trashed_page, page)


class Handler(review.Handler):
    """The review page's handler, with the app's screens and the pages, page data and vault API on top."""

    # One choice is read, changed and written at a time: two windows may save at once.
    settings_lock = threading.Lock()

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if not self.local():
            return self.send(403, b"forbidden", "text/plain")
        self.last_seen[0] = time.time()
        if path == "/api/ping":
            return self.json(200, {"root": str(self.store.root), "pid": os.getpid(), "version": VERSION})
        if path in SCREENS:
            return self.send(200, SCREENS[path].read_bytes(), "text/html")
        if path in NEW_PATH_BY_OLD_PATH:
            self.send_response(302)
            self.send_header("Location", NEW_PATH_BY_OLD_PATH[path])
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        if path in SCRIPTS:
            return self.send(200, (HERE / path.removeprefix("/")).read_bytes(), "text/javascript")
        if path == "/api/pages":
            return self.json(200, {"project": self.store.root.name, "pages": pages(self.store.root)})
        if path == "/api/marks":
            return self.json(200, {"pages": marked_pages(self.store.root)})
        if path.startswith("/pages/"):
            page = page_data.page_file(self.store.root, urllib.parse.unquote(path.removeprefix("/pages/")))
            if page is None:
                return self.send(404, b"not found", "text/plain")
            return self.send(200, with_tools(page.read_bytes()), "text/html")
        if path == "/api/page-data":
            page = page_data.page_file(self.store.root, urllib.parse.parse_qs(query).get("page", [""])[0])
            if page is None:
                return self.json(404, {"error": "no such page"})
            return self.json(200, {"collections": page_data.read(page), "file": page.as_uri()})
        if path == "/api/settings":
            return self.send_settings()
        if path == "/api/architecture":
            root = self.store.root
            return self.json(200, {"project": settings.project_name(root), **architecture.snapshot(root)})
        if path == "/api/vault":
            return self.json(200, vault.snapshot())
        if path == "/api/vault/known":
            return self.json(200, {"obsidian_vaults": vault.obsidian_vaults()})
        if path == "/api/vault/file":
            return self.send_vault_image(urllib.parse.parse_qs(query))
        if path in ("/api/vault/ai", "/api/vault/ai/diff"):
            return self.send_ai_copy(path, urllib.parse.parse_qs(query))
        super().do_GET()

    def send_ai_copy(self, path: str, params: dict[str, list[str]]) -> None:
        """Sends the agent's branch and the changes copied from it, or the notes the branch or a commit changes, or one
        note's diff."""
        connected_vault = vault.connected()
        if connected_vault is None:
            return self.json(409, {"error": "no vault connected"})
        branch, commit, file = (params.get(param_name, [""])[0] for param_name in ("branch", "commit", "file"))
        try:
            if path == "/api/vault/ai":
                return self.json(200, ai_copy.status(connected_vault))
            if file:
                return self.json(200, {"patch": ai_copy.patch(connected_vault, branch, file, commit)})
            return self.json(200, {"files": ai_copy.changed_files(connected_vault, branch, commit)})
        except ai_copy.Invalid as error:
            return self.json(400, {"error": str(error)})

    def send_vault_image(self, params: dict[str, list[str]]) -> None:
        """Finds the image that a note of the connected vault embeds, from the note's path and the embed's target, and
        sends it. This method serves only an image file inside the vault, and an SVG it sends runs no script."""
        connected_vault = vault.connected()
        if connected_vault is None:
            return self.send(409, b"no vault connected", "text/plain")
        embedded_image = vault.embed_file(connected_vault, params.get("note", [""])[0], params.get("target", [""])[0])
        # A note often embeds an image the vault lacks: 204 lets the editor show its link without a console error.
        if embedded_image is None:
            return self.send(204, b"", "text/plain")
        image_bytes = embedded_image.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", vault.MIME_TYPE_BY_SUFFIX[embedded_image.suffix.casefold()])
        self.send_header("Content-Length", str(len(image_bytes)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox")
        self.end_headers()
        self.wfile.write(image_bytes)

    def do_POST(self) -> None:
        if self.path == "/api/page-data":
            return self.save_page_data()
        if self.path.startswith("/api/pages/"):
            return self.change_page()
        if self.path in ("/api/context/delete", "/api/context/restore"):
            return self.change_context_file()
        if self.path == "/api/settings":
            return self.change_setting()
        if self.path == "/api/stop":
            return self.stop()
        if not self.path.startswith("/api/vault/"):
            return super().do_POST()
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            if self.path == "/api/vault/terms" and vault.connected() is None:
                # No vault is a normal state: the page keeps the agent's proposals and says how to save them.
                return self.json(200, {"vault": None, "terms": []})
            if self.path == "/api/vault/connect":
                vault.connect(body.get("path") or "")
            else:
                connected_vault = vault.connected()
                if connected_vault is None:
                    raise vault.Invalid("no vault connected")
                if self.path == "/api/vault/terms":
                    return self.json(200, {"vault": str(connected_vault), "name": connected_vault.name,
                                           "folders": vault.readable_folders(connected_vault),
                                           "terms": vault.term_notes(connected_vault, body.get("terms") or [])})
                if self.path == "/api/vault/link":
                    return self.json(200, vault.follow_link(connected_vault, str(body.get("target") or ""),
                                                            str(body.get("note") or "")))
                if self.path == "/api/vault/note":
                    return self.json(200, vault.save_note(connected_vault, body.get("path") or "", str(body.get("content") or ""),
                                                          body.get("base"), str(body.get("from") or "")))
                if self.path == "/api/vault/ai/merge":
                    return self.json(200, ai_copy.merge(connected_vault, str(body.get("branch") or ""),
                                                        [str(commit) for commit in body.get("commits") or []]))
                if self.path == "/api/vault/ai/revert":
                    return self.json(200, ai_copy.revert(connected_vault, str(body.get("commit") or "")))
                if self.path == "/api/vault/excluded":
                    vault.save_excluded(connected_vault, [str(folder) for folder in body.get("folders") or []])
                else:
                    return self.send(404, b"not found", "text/plain")
        except vault.Changed as error:
            return self.json(409, {"error": str(error)})
        except ai_copy.Refused as error:
            # A merge stopped by the user's own edits is an answer, not a failed request: the page shows the reason.
            return self.json(200, {**ai_copy.status(vault.connected()), "refused": str(error)})
        except (vault.Invalid, ai_copy.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, vault.snapshot())

    def change_page(self) -> None:
        """Renames, deletes or restores a page of the home page: `{path, title}`, answered with the project's pages."""
        body = self.posted(HEADER)
        if body is None:
            return
        root = self.store.root
        try:
            relative = str(body.get("path") or "")
            if self.path == "/api/pages/restore":
                restore_page(root, relative)
            else:
                page = page_data.page_file(root, relative)
                if page is None:
                    return self.json(404, {"error": "no such page"})
                if self.path == "/api/pages/rename":
                    rename_page(page, str(body.get("title") or ""))
                elif self.path == "/api/pages/delete":
                    delete_page(root, page)
                else:
                    return self.send(404, b"not found", "text/plain")
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"project": root.name, "pages": pages(root)})

    def change_context_file(self) -> None:
        """Deletes or restores a markdown file of the Context screen: `{path}`, answered with the files to review."""
        body = self.posted(HEADER)
        if body is None:
            return
        root = self.store.root
        try:
            relative = str(body.get("path") or "")
            if self.path == "/api/context/delete":
                delete_context_file(root, relative)
            else:
                restore_context_file(root, relative)
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, {"project": root.name, "version": review.version(self.store), "files": self.store.summary()})

    def send_settings(self) -> None:
        """Sends the parts of kulmine with the project's choice for each, and the request for a verify skill while the
        project lacks one."""
        root = self.store.root
        try:
            request = None if verify_skill.has_verify_skill(root, root) else verify_skill.REQUEST.read_text(encoding="utf-8")
            self.json(200, {"verify_skill_request": request, **settings.snapshot(root)})
        except (settings.Invalid, OSError) as error:
            self.json(400, {"error": str(error)})

    def change_setting(self) -> None:
        """Writes one choice of the project: `{key, option}`, answered with every setting."""
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            with self.settings_lock:
                settings.choose(self.store.root, str(body.get("key") or ""), str(body.get("option") or ""))
        except (ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.send_settings()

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
            page = page_data.page_file(self.store.root, str(body.get("page") or ""))
            if page is None:
                return self.json(404, {"error": "no such page"})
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
    try:
        server.serve_forever()
    finally:
        # A newer server may have written its own record since.
        if json.loads(record(root).read_text())["pid"] == os.getpid():
            record(root).unlink()


def again(root: Path) -> str:
    """The command that opens this project's web app."""
    return f"python3 {Path(__file__).resolve()} open --root {root}"


def failed(reason: str) -> int:
    # A skill's `!` command that exits non-zero aborts the skill, so the agent would never read the reason; a person
    # at a terminal gets a failing exit code instead.
    print(f"Could not start kulmine's web app: {reason}")
    return 1 if sys.stdout.isatty() else 0


SCREEN_NAMES = {"": "kulmine", "context": "Context", "glossary": "Glossary", "architecture": "Architecture",
                "settings": "Settings"}
# The screens that joined another one, by the name they had.
SCREEN_BY_OLD_NAME = {"review": "context", "vault": "context#vault", "flow": "architecture#flow"}


def start(root: Path, screen: str = "", open_browser: bool = False) -> int:
    """Start or find the server of `root` and print the address of `screen`: a name in `SCREEN_NAMES`, an old one, or a
    page's path."""
    screen = SCREEN_BY_OLD_NAME.get(screen, screen)
    server = running(root)
    if server and server.get("version") != VERSION:
        stop(server)
        server = None
    if server:
        url = server["url"]
    else:
        try:
            probe = socket.socket()
            probe.bind(("127.0.0.1", 0))
            probe.close()
        except OSError as error:
            if os.environ.get("CLAUDECODE"):
                return failed(f"binding a local port failed ({error}). Claude Code's sandbox blocks this unless "
                              "sandbox.network.allowLocalBinding is true; run this command outside the sandbox: "
                              f"{again(root)}")
            return failed(f"this machine refused a port on 127.0.0.1 ({error}); a firewall or a security tool may "
                          "block local servers")
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_serve", "--root", str(root)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                 start_new_session=True, text=True)
        url = (child.stdout.readline() if child.stdout else "").strip()
        if not url:
            reason = (child.stderr.read() if child.stderr else "").strip().splitlines()
            return failed(f"the server exited before giving an address ({reason[-1] if reason else 'no output'}); "
                          f"run {again(root)} again, or python3 {Path(__file__).resolve()} _serve --root {root} to see it fail")
        if child.stderr:
            child.stderr.close()
    print(f"{SCREEN_NAMES.get(screen.partition('#')[0], 'Page')} of {root.name}: {url}{screen}")
    if open_browser:
        import webbrowser
        webbrowser.open(url + screen)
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
                        help="the screen to open: context (the review and the vault), glossary, architecture, "
                             "settings, or the file of a page in .kulmine/pages (default: the home page)")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                        help="a folder of the repository (default: the current directory)")
    parser.add_argument("--no-open", action="store_true", help="print the address without opening a browser")
    options = parser.parse_args(argv)
    root = approvals.git_root(options.root)
    screen = options.screen
    if screen not in SCREEN_NAMES and screen not in SCREEN_BY_OLD_NAME:
        page = Path(screen).resolve()
        if page.suffix != ".html" or not page.is_file() or not page.is_relative_to(root / PAGES):
            parser.error(f"{screen} is neither {', '.join(filter(None, SCREEN_NAMES))} nor a page in {root / PAGES}")
        screen = "pages/" + urllib.parse.quote(str(page.relative_to(root / PAGES)))
    return start(root, screen,
                 open_browser=not options.no_open and sys.stdout.isatty())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
