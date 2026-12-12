#!/usr/bin/env python3
"""Serve a project's review page: every context file split into sections, each approved, compared with its approved
text or commented on by the person, and the glossary page at `/glossary`.

`review.py [open] [--root DIR] [--no-open]` starts a server for the git repository around DIR (the current directory
by default) in the background, or finds the one already running, and prints its address. Approvals and comments are
kept in `.kulmine/approvals.json` (`approvals.py`).

`review.py comments` prints the person's open comments as JSON lines; `review.py reply ID TEXT` answers one as the
agent and resolves it. Running servers are recorded under `$KULMINE_REVIEW_HOME`, by default
`${XDG_STATE_HOME:-~/.local/state}/kulmine-review`. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "domain-modeling" / "scripts"))
import approvals  # noqa: E402
import glossary  # noqa: E402

PAGE = HERE / "review.html"
SERVERS = Path(os.environ.get("KULMINE_REVIEW_HOME")
               or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "kulmine-review") / "servers"
IDLE_SECONDS = 30 * 60
HEADER = "X-Kulmine-Review"


class Handler(glossary.Handler):
    """The glossary page's handler, with the review page at `/`, the glossary page at `/glossary` and the review API
    under `/api/review/`."""

    store: approvals.Store

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if not self.local():
            return self.send(403, b"forbidden", "text/plain")
        if path == "/":
            self.last_seen[0] = time.time()
            return self.send(200, PAGE.read_bytes(), "text/html")
        if path == "/glossary":
            self.last_seen[0] = time.time()
            return self.send(200, glossary.PAGE.read_bytes(), "text/html")
        if path == "/api/review/files":
            self.last_seen[0] = time.time()
            return self.json(200, {"project": self.store.root.name, "version": version(self.store),
                                   "files": self.store.summary()})
        if path == "/api/review/file":
            self.last_seen[0] = time.time()
            name = urllib.parse.parse_qs(query).get("path", [""])[0]
            if name not in approvals.context_files(self.store.root):
                return self.json(404, {"error": f"{name} is not a context file of this project"})
            return self.json(200, {"path": name, "version": version(self.store),
                                   "sections": self.store.file_status(name)})
        if path == "/api/review/version":
            self.last_seen[0] = time.time()
            return self.json(200, {"version": version(self.store)})
        super().do_GET()

    def do_POST(self) -> None:
        if not self.path.startswith("/api/review/"):
            return super().do_POST()
        self.last_seen[0] = time.time()
        # A page on another site can post here too; only this page's own requests carry this header.
        if not self.local() or self.headers.get(HEADER) != "1":
            return self.send(403, b"forbidden", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            action = {"/api/review/approve": self.store.approve, "/api/review/approve-file": self.store.approve_file,
                      "/api/review/comment": self.store.comment, "/api/review/resolve": self.store.resolve,
                      }.get(self.path)
            if action is None:
                return self.send(404, b"not found", "text/plain")
            action(body)
        except approvals.Conflict as error:
            return self.json(409, {"error": str(error)})
        except (approvals.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        name = body.get("path") or ""
        self.json(200, {"path": name, "version": version(self.store), "sections": self.store.file_status(name)})


def version(store: approvals.Store) -> str:
    """Changes when the approvals or any context file change, so the page reloads after the agent edits a file."""
    digest = hashlib.sha256(store.version().encode())
    for path in approvals.context_files(store.root):
        try:
            stat = (store.root / path).stat()
            digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size}".encode())
        except OSError:
            pass
    return digest.hexdigest()[:16]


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
    """The command that opens this project's review page."""
    return f"python3 {Path(__file__).resolve()} open --root {root}"


def failed(reason: str) -> int:
    # A skill's `!` command that exits non-zero aborts the skill, so the agent would never read the reason; a person
    # at a terminal gets a failing exit code instead.
    print(f"Could not start the review page's server: {reason}")
    return 1 if sys.stdout.isatty() else 0


def start(root: Path, page: str = "", open_browser: bool = False) -> int:
    """Start or find the server of `root` and print the address of `page` ("" for the review page, "glossary")."""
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
    print(f"{'Glossary' if page == 'glossary' else 'Context review'} of {root.name}: {url}{page}")
    if open_browser:
        import webbrowser
        webbrowser.open(url + page)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["_serve"]:
        serve(approvals.git_root(Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path.cwd()),
              int(argv[argv.index("--port") + 1]) if "--port" in argv else 0)
        return 0
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["open", *argv]
    parser = argparse.ArgumentParser(prog="review.py", description=(__doc__ or "").split("\n\n")[0])
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                       help="a folder of the repository to review (default: the current directory)")
    commands = parser.add_subparsers(dest="command", metavar="{open,comments,reply}")
    opening = commands.add_parser("open", parents=[where], help="start or find the page's server and open it (default)",
                                  description="Start the review page's server for the repository in the background, "
                                  "or find the one already running, print its address and open it in the browser. "
                                  "The server stops after 30 minutes unused.")
    opening.add_argument("--no-open", action="store_true", help="print the address without opening a browser")
    commands.add_parser("comments", parents=[where], help="print the open comments the person left on the page",
                        description="Print the person's open comments on sections, one JSON line each, with the id "
                        "that reply takes.")
    replying = commands.add_parser("reply", parents=[where], help="answer a comment as the agent and resolve it",
                                   description="Post an answer under a comment and resolve the comment.")
    replying.add_argument("id", help="the comment's id, as comments prints it")
    replying.add_argument("text", help="the answer")
    options = parser.parse_args(argv)
    root = approvals.git_root(options.root)
    store = approvals.Store(root)
    if options.command == "comments":
        for comment in store.open_comments():
            print(json.dumps(comment, ensure_ascii=False))
        return 0
    if options.command == "reply":
        try:
            print(json.dumps(store.reply(options.id, options.text), ensure_ascii=False))
        except approvals.Invalid as error:
            print(error, file=sys.stderr)
            return 1
        return 0
    return start(root, open_browser=not options.no_open and sys.stdout.isatty())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
