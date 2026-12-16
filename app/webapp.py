#!/usr/bin/env python3
"""Serve kulmine's web app for a project: the home page with the project's pages, the context review at `/review`,
the glossary at `/glossary` and the Obsidian vault at `/vault`.

`webapp.py [open] [SCREEN] [--root DIR] [--no-open]` starts the server of the git repository around DIR (the current directory by
default) in the background, or finds the one already running, and prints its address. Running servers are recorded
under `$KULMINE_APP_HOME`, by default `${XDG_STATE_HOME:-~/.local/state}/kulmine-app`, and stop after 30 minutes
unused. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
for scripts in (HERE, PLUGIN / "skills" / "context-review" / "scripts", PLUGIN / "skills" / "domain-modeling" / "scripts"):
    sys.path.insert(0, str(scripts))
import approvals  # noqa: E402
import glossary  # noqa: E402
import review  # noqa: E402
import vault  # noqa: E402

SERVERS = Path(os.environ.get("KULMINE_APP_HOME")
               or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "kulmine-app") / "servers"
IDLE_SECONDS = 30 * 60
HEADER = "X-Kulmine-App"
PAGES = Path(".kulmine") / "pages"
TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
ARTIFACT = re.compile(r'<meta name="kulmine:artifact" content="([^"]+)"', re.I)
SCREENS = {"/": HERE / "home.html", "/vault": HERE / "vault.html", "/review": review.PAGE, "/glossary": glossary.PAGE}


def pages(root: Path) -> list[dict]:
    """The project's kulmine pages in `.kulmine/pages/`, the newest first."""
    found = []
    for page in (root / PAGES).rglob("*.html"):
        head = page.read_text(encoding="utf-8", errors="replace")[:4000]
        title, artifact = TITLE.search(head), ARTIFACT.search(head)
        relative = page.relative_to(root / PAGES)
        found.append({"path": str(relative), "type": relative.parts[0] if len(relative.parts) > 1 else "",
                      "title": title[1].strip() if title else page.stem, "artifact": artifact[1] if artifact else None,
                      "modified": page.stat().st_mtime})
    return sorted(found, key=lambda page: -page["modified"])


class Handler(review.Handler):
    """The review page's handler, with the app's screens and the pages and vault API on top."""

    def do_GET(self) -> None:
        path, _, _ = self.path.partition("?")
        if not self.local():
            return self.send(403, b"forbidden", "text/plain")
        self.last_seen[0] = time.time()
        if path in SCREENS:
            return self.send(200, SCREENS[path].read_bytes(), "text/html")
        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        if path in ("/nav.js", "/terms.js"):
            return self.send(200, (HERE / path.removeprefix("/")).read_bytes(), "text/javascript")
        if path == "/api/pages":
            return self.json(200, {"project": self.store.root.name, "pages": pages(self.store.root)})
        if path.startswith("/pages/"):
            folder = (self.store.root / PAGES).resolve()
            page = (folder / urllib.parse.unquote(path.removeprefix("/pages/"))).resolve()
            if page.suffix != ".html" or not page.is_file() or not page.is_relative_to(folder):
                return self.send(404, b"not found", "text/plain")
            return self.send(200, page.read_bytes(), "text/html")
        if path == "/api/vault":
            return self.json(200, vault.snapshot())
        if path == "/api/vault/known":
            return self.json(200, {"obsidian_vaults": vault.obsidian_vaults()})
        super().do_GET()

    def do_POST(self) -> None:
        if not self.path.startswith("/api/vault/"):
            return super().do_POST()
        self.last_seen[0] = time.time()
        # A page on another site can post here too; only this app's own requests carry this header.
        if not self.local() or self.headers.get(HEADER) != "1":
            return self.send(403, b"forbidden", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path == "/api/vault/terms" and vault.connected() is None:
                # No vault is a normal state: the page keeps the agent's proposals and says how to save them.
                return self.json(200, {"vault": None, "terms": []})
            if self.path == "/api/vault/connect":
                vault.connect(body.get("path") or "")
            else:
                connected = vault.connected()
                if connected is None:
                    raise vault.Invalid("no vault connected")
                if self.path == "/api/vault/terms":
                    return self.json(200, {"vault": str(connected),
                                           "terms": vault.term_notes(connected, body.get("terms") or [])})
                if self.path == "/api/vault/note":
                    return self.json(200, vault.save_note(connected, body.get("path") or "", str(body.get("content") or ""),
                                                          body.get("base")))
                if self.path == "/api/vault/role":
                    vault.save_role(connected, body.get("name") or "", body.get("folders") or [], body.get("old") or "")
                elif self.path == "/api/vault/role-delete":
                    vault.delete_role(connected, body.get("slug") or "")
                else:
                    return self.send(404, b"not found", "text/plain")
        except vault.Changed as error:
            return self.json(409, {"error": str(error)})
        except (vault.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        self.json(200, vault.snapshot())


# ---------------------------------------------------------------------------------------------------------------------
# One background server per repository, found again by the next `open`.

def record(root: Path) -> Path:
    return SERVERS / (hashlib.sha256(str(root).encode()).hexdigest()[:16] + ".json")


def running(root: Path) -> str | None:
    try:
        url = json.loads(record(root).read_text())["url"]
        with urllib.request.urlopen(url + "api/ping", timeout=2) as response:
            if json.load(response)["root"] == str(root):
                return url
    except Exception:
        pass
    return None


def serve(root: Path, port: int) -> None:
    Handler.project = glossary.Project(root)
    Handler.store = approvals.Store(root)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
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
        record(root).unlink(missing_ok=True)


def again(root: Path) -> str:
    """The command that opens this project's web app."""
    return f"python3 {Path(__file__).resolve()} open --root {root}"


def failed(reason: str) -> int:
    # A skill's `!` command that exits non-zero aborts the skill, so the agent would never read the reason; a person
    # at a terminal gets a failing exit code instead.
    print(f"Could not start kulmine's web app: {reason}")
    return 1 if sys.stdout.isatty() else 0


SCREEN_NAMES = {"": "kulmine", "review": "Context review", "glossary": "Glossary", "vault": "Obsidian vault"}


def start(root: Path, screen: str = "", open_browser: bool = False) -> int:
    """Start or find the server of `root` and print the address of `screen` ("", "review", "glossary" or "vault")."""
    url = running(root)
    if url is None:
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
    print(f"{SCREEN_NAMES.get(screen, 'Page')} of {root.name}: {url}{screen}")
    if open_browser:
        import webbrowser
        webbrowser.open(url + screen)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["_serve"]:
        serve(approvals.git_root(Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path.cwd()),
              int(argv[argv.index("--port") + 1]) if "--port" in argv else 0)
        return 0
    if argv[:1] == ["open"]:
        argv = argv[1:]
    parser = argparse.ArgumentParser(prog="kulmine open", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("screen", nargs="?", default="",
                        help="the screen to open: review, glossary, vault, or the file of a page in .kulmine/pages "
                             "(default: the home page)")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                        help="a folder of the repository (default: the current directory)")
    parser.add_argument("--no-open", action="store_true", help="print the address without opening a browser")
    options = parser.parse_args(argv)
    root = approvals.git_root(options.root)
    screen = options.screen
    if screen not in SCREEN_NAMES:
        page = Path(screen).resolve()
        if page.suffix != ".html" or not page.is_file() or not page.is_relative_to(root / PAGES):
            parser.error(f"{screen} is neither review, glossary, vault nor a page in {root / PAGES}")
        screen = "pages/" + urllib.parse.quote(str(page.relative_to(root / PAGES)))
    return start(root, screen,
                 open_browser=not options.no_open and sys.stdout.isatty())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
