#!/usr/bin/env python3
"""Serve the review of a project's markdown files: every file split into sections, each approved, compared with its approved
text or commented on by the person.

`review.py [open] [FILE] [--root DIR] [--no-open]` opens a file, for the git repository around DIR (the current directory by
default), on its screen of kulmine's web app (`app/webapp.py`): a harness file on Architecture, any other on Context. Without
FILE it opens Context and prints the address of Architecture too. It starts the app's server if none is running. Approvals
and comments are kept in `.kulmine/approvals.json` (`approvals.py`).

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

HEADER = glossary.HEADER


class Handler(glossary.Handler):
    """The glossary's handler with the review API under `/api/review/`; the web app's handler (`app/webapp.py`) adds the
    screens."""

    store: approvals.Store

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if not self.local():
            return self.send(403, b"forbidden", "text/plain")
        self.last_seen[0] = time.time()
        asked = urllib.parse.parse_qs(query)
        # The side of the review a screen shows: the harness files, or the project context.
        is_harness = asked.get("side") == ["harness"]
        if path == "/api/review/files":
            return self.json(200, {"project": self.store.root.name, "version": version(self.store),
                                   "files": self.store.summary()})
        if path == "/api/review/search":
            return self.json(200, {"matches": self.store.search(asked.get("q", [""])[0], is_harness)})
        if path == "/api/review/comments":
            return self.json(200, {"version": self.store.version(), "threads": self.store.threads(is_harness)})
        if path == "/api/review/file":
            name = asked.get("path", [""])[0]
            if name not in approvals.context_files(self.store.root):
                return self.json(404, {"error": f"{name} is not a markdown file under review in this project"})
            return self.json(200, file_answer(self.store, name))
        if path == "/api/review/version":
            return self.json(200, {"version": version(self.store)})
        super().do_GET()

    def do_POST(self) -> None:
        if not self.path.startswith("/api/review/"):
            return super().do_POST()
        body = self.posted(HEADER)
        if body is None:
            return
        try:
            action = {"/api/review/approve": self.store.approve, "/api/review/approve-file": self.store.approve_file,
                      "/api/review/comment": self.store.comment, "/api/review/resolve": self.store.resolve,
                      "/api/review/restore-comment": self.store.restore_comment,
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
    """Changes when the approvals, the glossary or any file under review change, so the page reloads after the agent edits one."""
    digest = hashlib.sha256(store.version().encode())
    try:
        stat = (store.root / approvals.disabled.STORE).stat()
        digest.update(f"disabled:{stat.st_mtime_ns}:{stat.st_size}".encode())
    except OSError:
        pass
    for path in [approvals.GLOSSARY, *approvals.context_files(store.root)]:
        try:
            stat = (store.root / path).stat()
            digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size}".encode())
        except OSError:
            pass
    return digest.hexdigest()[:16]


def open_app(root: Path, screen: str, open_browser: bool, others: tuple[str, ...] = ()) -> int:
    """Start or find kulmine's web app for `root` (`app/webapp.py`) and print the address of `screen`, then those of the
    `others`."""
    sys.path.insert(0, str(HERE.parents[2] / "app"))
    import webapp  # the web app's server; imported here because it imports this module
    return webapp.start(root, screen, open_browser, others)


def screen_of(path: str) -> str:
    """The address, in the web app, of the file at `path` from the project's root."""
    if approvals.harness_files.is_harness_path(path):
        return f"architecture?file={urllib.parse.quote(path)}"
    return f"context#{urllib.parse.quote(path)}"


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("open", "comments", "reply", "-h", "--help"):
        argv = ["open", *argv]
    parser = argparse.ArgumentParser(prog="review.py", description=(__doc__ or "").split("\n\n")[0])
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                       help="a folder of the repository to review (default: the current directory)")
    commands = parser.add_subparsers(dest="command", metavar="{open,comments,reply}")
    opening = commands.add_parser("open", parents=[where], help="start or find the app's server and open the review (default)",
                                  description="Start the web app's server for the repository in the background, "
                                  "or find the one already running, print the address of the review and open it in the "
                                  "browser: a harness file on the Architecture screen, any other on Context. "
                                  "The server stops after 30 minutes unused.")
    opening.add_argument("file", nargs="?", type=Path, metavar="FILE",
                         help="the markdown file to open (default: Context, with the address of Architecture printed too)")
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
    open_browser = not options.no_open and sys.stdout.isatty()
    if options.file is None:
        return open_app(root, "context", open_browser, others=("architecture",))
    path = approvals.relative(root, str(options.file.resolve()))
    if path != approvals.GLOSSARY and path not in approvals.context_files(root):
        parser.error(f"{options.file} is not a markdown file under review in {root}")
    return open_app(root, screen_of(path), open_browser)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
