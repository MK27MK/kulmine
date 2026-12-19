#!/usr/bin/env python3
"""Serve a project's review page: every context file split into sections, each approved, compared with its approved
text or commented on by the person.

`review.py [open] [--root DIR] [--no-open]` opens the page at `/context` of kulmine's web app for the git repository
around DIR (the current directory by default, `app/webapp.py`), starting its server if none is running, and prints its
address. Approvals and comments are kept in `.kulmine/approvals.json` (`approvals.py`).

`review.py comments` prints the person's open comments as JSON lines; `review.py reply ID TEXT` answers one as the
agent and resolves it. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "domain-modeling" / "scripts"))
import approvals  # noqa: E402
import glossary  # noqa: E402

PAGE = HERE / "review.html"
HEADER = "X-Kulmine-Review"


class Handler(glossary.Handler):
    """The glossary page's handler, with the review page at `/`, the glossary page at `/glossary` and the review API
    under `/api/review/`; the web app's handler (`app/webapp.py`) moves the review page to `/context`."""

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
            return self.json(200, file_answer(self.store, name))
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
                      "/api/review/disable": self.store.disable, "/api/review/enable": self.store.enable,
                      }.get(self.path)
            if action is None:
                return self.send(404, b"not found", "text/plain")
            result = action(body)
        except approvals.Conflict as error:
            return self.json(409, {"error": str(error), "lost": isinstance(error, approvals.LostPlace)})
        except (approvals.Invalid, ValueError, OSError) as error:
            return self.json(400, {"error": str(error)})
        answer = file_answer(self.store, body.get("path") or "")
        if self.path in ("/api/review/disable", "/api/review/enable"):
            answer["done"] = result  # the part's id, or where its text went back: the page's undo needs it
        self.json(200, answer)


def file_answer(store: approvals.Store, name: str) -> dict:
    """A file as the page draws it: its sections, with the disabled parts in their places, and the parts that lost
    their place."""
    return {"path": name, "version": version(store), "sections": store.file_status(name), "lost": store.lost_parts(name)}


def version(store: approvals.Store) -> str:
    """Changes when the approvals or any context file change, so the page reloads after the agent edits a file."""
    digest = hashlib.sha256(store.version().encode())
    try:
        stat = (store.root / approvals.disabled.STORE).stat()
        digest.update(f"disabled:{stat.st_mtime_ns}:{stat.st_size}".encode())
    except OSError:
        pass
    for path in approvals.context_files(store.root):
        try:
            stat = (store.root / path).stat()
            digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size}".encode())
        except OSError:
            pass
    return digest.hexdigest()[:16]


def open_app(root: Path, screen: str, open_browser: bool) -> int:
    """Start or find kulmine's web app for `root` (`app/webapp.py`) and print the address of `screen`."""
    sys.path.insert(0, str(HERE.parents[2] / "app"))
    import webapp  # the web app's server; imported here because it imports this module
    return webapp.start(root, screen, open_browser)


def main(argv: list[str]) -> int:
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
    return open_app(root, "context", open_browser=not options.no_open and sys.stdout.isatty())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
