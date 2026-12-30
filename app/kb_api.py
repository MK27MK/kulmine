"""The web app's routes for the knowledge base (KB) screen, under `/api/kb/`.

`KBRoutes` is a part of the web app's request handler (`webapp.py`). The screen reads the two sides of the KB,
the user's `mine` and the agent's `ai` (`state`, `note`, `reached`, `search`, `search-text`, `pages`, `file`), sends each
change of the user to `change` with the name of its operation, reads and writes their comments (`comments`), and keeps the
KB's settings (`excluded`, `ids`, `backup`, `snippets`). The connection of a KB, the start of its git repository and of the one on GitHub
are in `kb_connection.py` (`known`, `look`, `pick-folder`, `connect`, `repository`, `remote`).

An HTML note opens under `/kb/files/`, at an address with its folders, so that its stylesheet, its images and its links reach
the files beside it. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
from collections.abc import Callable
from pathlib import Path

import ai_copy
import kb as kb_module
import kb_backup
import kb_comments
import kb_connection
import kb_ids
import latex_snippets
import note_text
import page_data
from kb_compare import MINE, SIDES
from kb_sides import KBSides

APP_HEADER = "X-Kulmine-App"
MIME_TYPE_BY_SUFFIX = {**kb_module.MIME_TYPE_BY_SUFFIX, ".pdf": "application/pdf", ".html": "text/html",
                       ".htm": "text/html"}
# A page from the web runs its own scripts, apart from the app's address: it reaches neither the KB nor the API.
SANDBOX_BY_TYPE = {"text/html": "sandbox allow-scripts allow-popups", "application/pdf": "",
                   "image/svg+xml": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}
# `/kb/files/<side>/<path in the KB>`.
FILES_PREFIX = "/kb/files/"
# The files an HTML note loads from the folders of the KB, beside the ones the screen shows.
MIME_TYPE_OF_ASSET_BY_SUFFIX = {**MIME_TYPE_BY_SUFFIX, ".css": "text/css"}
# The sandbox hides the note's address from the screen around it. The note sends the screen each click on a link to another file
# of the KB, and the screen opens that file with its own name and tools.
LINKS_TAG = b"""<script>if (window.parent !== window) addEventListener("click", event => {
  const link = event.target.closest?.("a[href]");
  if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (link.hasAttribute("download") || !["", "_self"].includes(link.getAttribute("target") ?? "")) return;
  let address;
  try { address = new URL(link.getAttribute("href"), document.baseURI); } catch { return; }
  if (address.origin !== location.origin || !address.pathname.startsWith("/kb/files/") || address.pathname === location.pathname) return;
  event.preventDefault();
  parent.postMessage({linkedFile: address.pathname + address.hash}, location.origin);
});</script>"""

_sides_by_kb: dict[Path, KBSides] = {}
_sides_lock = threading.Lock()


def sides_of_connected_kb() -> KBSides | None:
    """The two sides of the connected KB, with the undo history they had: one object for every request."""
    connected_kb = kb_module.connected()
    if connected_kb is None:
        return None
    with _sides_lock:
        return _sides_by_kb.setdefault(connected_kb, KBSides(connected_kb))


def without_broken_characters(content: object) -> str:
    """The JSON text of an answer. A byte that is no character of a note arrives as `�`, since a browser refuses the
    stand-in character Python keeps for such a byte."""
    return json.dumps(content, ensure_ascii=False).encode("utf-8", errors="replace").decode()


class KBRoutes:
    """The methods the web app's handler takes for the KB."""

    def kb_routes(self) -> dict[str, Callable[[dict[str, str]], None]]:
        return {"/api/kb/state": self.send_kb_state, "/api/kb/note": self.send_kb_note,
                "/api/kb/reached": self.send_kb_link_key, "/api/kb/search": self.send_kb_matches,
                "/api/kb/search-text": self.send_kb_passages,
                "/api/kb/pages": self.send_kb_pages, "/api/kb/known": self.send_kb_proposals,
                "/api/kb/file": self.send_kb_file, "/api/kb/snippets": self.send_kb_snippets,
                "/api/kb/comments": self.send_kb_comments}

    def get_kb(self, path: str, query: str) -> bool:
        """Answer a reading of the KB screen. Returns whether the path is one of its own."""
        route = self.kb_routes().get(path)
        if path.startswith(FILES_PREFIX):
            def route(_: dict[str, str]) -> None:
                self.send_kb_file_at(path.removeprefix(FILES_PREFIX))
        if route is None:
            return False
        try:
            route({name: values[0] for name, values in urllib.parse.parse_qs(query).items()})
        except kb_module.Changed as error:
            self.json(409, {"error": str(error)})
        except (kb_module.Invalid, ai_copy.Invalid, OSError, ValueError) as error:
            self.json(400, {"error": str(error)})
        return True

    def send_json_text(self, content: object) -> None:
        self.send(200, without_broken_characters(content).encode(), "application/json")

    def open_sides(self) -> KBSides:
        sides = sides_of_connected_kb()
        if sides is None:
            raise kb_module.Invalid("No KB connected. Connect one on the KB screen.")
        return sides

    def send_kb_state(self, parameters: dict[str, str]) -> None:
        """Every file of both sides, or 204 when the screen has the latest `version` already."""
        sides = sides_of_connected_kb()
        if sides is None:
            return self.send_json_text({"kb": None})
        kb_state = sides.state()
        backed_up_at = kb_backup.latest_backup(sides.kb)["at"]
        version = f"{kb_state['version']}-{backed_up_at:.0f}-{kb_backup.minutes_between_backups(sides.kb)}"
        if parameters.get("version") == version:
            return self.send(204, b"", "application/json")
        self.send_json_text({**kb_state, "kb": str(sides.kb), "version": version,
                             "backup": kb_backup.backup_state(sides.kb)})

    def send_kb_proposals(self, _: dict[str, str]) -> None:
        self.send_json_text(kb_connection.proposals())

    def send_kb_note(self, parameters: dict[str, str]) -> None:
        self.send_json_text(self.open_sides().note(parameters.get("key", "")))

    def send_kb_link_key(self, parameters: dict[str, str]) -> None:
        """The key of the file that a link of the note at `note` reaches on one side, null when there is none."""
        side = parameters.get("side") or MINE
        comparison = self.open_sides().comparison()
        version = comparison.version_by_side.get(side)
        path = version.reached(parameters.get("target", ""), parameters.get("note", "")) if version else None
        self.send_json_text({"key": comparison.key_by_path_by_side[side][path] if path else None})

    def send_kb_matches(self, parameters: dict[str, str]) -> None:
        self.send_json_text({"matches": self.open_sides().search(parameters.get("q", ""))})

    def send_kb_passages(self, parameters: dict[str, str]) -> None:
        self.send_json_text(self.open_sides().search_text(parameters.get("q", "")))

    def send_kb_pages(self, _: dict[str, str]) -> None:
        """The pages of every project of this machine, each with its address in this web app."""
        projects = []
        for root in dict.fromkeys((self.store.root, *page_data.projects())):
            is_this_project = root == self.store.root
            prefix = "" if is_this_project else f"@{page_data.project_id(root)}/"
            project_pages = [{**page, "address": prefix + page["path"]} for page in self.pages_of(root)]
            if project_pages:
                projects.append({"id": page_data.project_id(root), "name": root.name, "path": str(root),
                                 "is_this": is_this_project, "pages": project_pages})
        self.send_json_text({"projects": projects})

    def send_kb_snippets(self, _: dict[str, str]) -> None:
        self.send_json_text(latex_snippets.of_kb(self.open_sides().kb))

    def send_kb_comments(self, _: dict[str, str]) -> None:
        """The user's comments on the notes, in the form of a page's store. Without a KB there are none."""
        sides = sides_of_connected_kb()
        self.send_json_text({"collections": self.commented_notes(sides) if sides else {}})

    @staticmethod
    def commented_notes(sides: KBSides) -> dict[str, dict]:
        return kb_comments.read(sides.kb, kb_comments.Notes(sides.kb, sides.version))

    def send_kb_file(self, parameters: dict[str, str]) -> None:
        """A file of one side: the one of `key`, or the one that the note at `note` embeds as `target`. An HTML file opens
        at its address under `FILES_PREFIX`."""
        side = parameters.get("side") or MINE
        if side not in SIDES:
            raise kb_module.Invalid(f"{side} is not a side of the KB.")
        sides = self.open_sides()
        comparison = sides.comparison()
        version = comparison.version_by_side[side]
        if version is None:
            return self.send(404, b"not found", "text/plain")
        if "key" in parameters:
            pair = comparison.pair_by_key.get(parameters["key"])
            path = pair.path(side) if pair else None
        else:
            target = urllib.parse.unquote(parameters.get("target", "").split("#", 1)[0].split("|", 1)[0])
            path = version.reached(target, parameters.get("note", "")) if target.strip() else None
        media_type = MIME_TYPE_BY_SUFFIX.get(Path(path or "").suffix.casefold())
        if path is None or media_type is None:
            # A note often embeds a file the KB lacks: 204 lets the editor show its link without a console error.
            return self.send(204, b"", "text/plain")
        if note_text.is_html(path):
            return self.redirect(f"{FILES_PREFIX}{side}/{urllib.parse.quote(path, errors='surrogateescape')}")
        self.send_sandboxed_file(sides.root_by_side[side] / path, media_type)

    def send_kb_file_at(self, address: str) -> None:
        """The file at `<side>/<path>`, for an HTML note and the files it loads. A markdown note opens on the KB screen, and an
        HTML file that was a page of kulmine opens as such."""
        side, _, asked_path = urllib.parse.unquote(address, errors="surrogateescape").partition("/")
        sides = self.open_sides()
        comparison = sides.comparison()
        version = comparison.version_by_side.get(side)
        path = version.path_like(asked_path) if version else None
        # A file of the KB may be a symbolic link to one outside it.
        if path is None or not kb_module.inside(sides.root_by_side[side], sides.root_by_side[side] / path):
            return self.send(404, b"not found", "text/plain")
        key = comparison.key_by_path_by_side[side][path]
        if path.casefold().endswith(".md"):
            return self.redirect(f"/kb#{urllib.parse.quote(key, safe='', errors='surrogateescape')}")
        if note_text.is_html(path) and side == MINE and key in page_data.stored_json("kept-pages.json"):
            return self.redirect(f"/pages/@kb/{key}.html")
        media_type = MIME_TYPE_OF_ASSET_BY_SUFFIX.get(Path(path).suffix.casefold())
        if media_type is None:
            return self.send(404, b"not found", "text/plain")
        self.send_sandboxed_file(sides.root_by_side[side] / path, media_type, LINKS_TAG if note_text.is_html(path) else b"")

    def send_sandboxed_file(self, file: Path, media_type: str, addition: bytes = b"") -> None:
        """Send a file someone else may have written, with the given media type and out of reach of the app's address.
        `addition` goes after its content."""
        content = file.read_bytes() + addition
        self.send_response(200)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if policy := SANDBOX_BY_TYPE.get(media_type, "default-src 'none'; sandbox"):
            self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(content)

    def note_content(self, body: dict) -> str:
        """The content of a note a page saves, a new one with its id when the KB's notes have ids."""
        path, content = str(body.get("path") or ""), str(body.get("content") or "")
        if body.get("base") is not None or body.get("from") or note_text.id_of(path, content):
            return content
        has_ids = kb_ids.has_ids(self.open_sides().comparison().version_by_side[MINE])
        return note_text.with_id(path, content, note_text.new_id()) if has_ids else content

    def post_kb_connection(self, path: str, body: dict) -> dict | None:
        """Run a connection step that needs no connected KB and return its answer; None for any other path."""
        folder = str(body.get("path") or "")
        if path == "/api/kb/look":
            return kb_connection.looked_at(folder)
        if path == "/api/kb/pick-folder":
            return {"path": kb_connection.picked_folder()}
        if path == "/api/kb/connect":
            private_folders = body.get("private")
            kb_connection.connect(folder, None if private_folders is None else
                                  [str(private_folder) for private_folder in private_folders], bool(body.get("is_new")))
            return kb_module.snapshot()
        return None

    def post_kb(self, path: str, body: dict) -> dict | None:
        """Run a change of the KB screen or of its settings, and return the answer; None for a path of another part of
        the app."""
        if path == "/api/kb/change":
            return self.changed_kb(self.open_sides(), body)
        if path == "/api/kb/comments":
            sides = self.open_sides()
            kb_comments.write(sides.kb, str(body.get("collection") or ""), body.get("id"), str(body.get("operation") or "set"),
                              body.get("doc"), kb_comments.Notes(sides.kb, sides.version))
            return {"collections": self.commented_notes(sides)}
        if path == "/api/kb/ids":
            return kb_ids.give_ids(self.open_sides().kb)
        if path == "/api/kb/snippets":
            kb = self.open_sides().kb
            latex_snippets.save(kb, str(body.get("source") or ""))
            return dict(latex_snippets.of_kb(kb))
        if path == "/api/kb/repository":
            kb = self.open_sides().kb
            kb_connection.start_repository(kb)
            return kb_backup.backup_state(kb)
        if path == "/api/kb/remote":
            kb = self.open_sides().kb
            kb_connection.connect_remote(kb, str(body.get("address") or "").strip())
            return kb_backup.backup_state(kb)
        if path == "/api/kb/backup":
            kb = self.open_sides().kb
            if "minutes" in body:
                kb_backup.choose_minutes(int(body["minutes"]))
            else:
                if not ai_copy.is_repository(kb):
                    raise kb_module.Invalid(ai_copy.NO_REPOSITORY)
                kb_backup.back_up_and_record(kb)
            return kb_backup.backup_state(kb)
        return None

    def changed_kb(self, sides: KBSides, change: dict) -> dict:
        """The answer of one operation of `KBSides`, with the parameters the screen sent."""
        def words(name: str) -> str:
            return str(change.get(name) or "")

        def listed(name: str) -> list[str]:
            return [str(element) for element in change.get(name) or []]

        side, source = words("side"), words("source")
        if {side, source} - {*SIDES, ""}:
            raise kb_module.Invalid("The side must be `mine` or `ai`.")
        operations: dict[str, Callable[[], dict]] = {
            "edit": lambda: sides.edit(words("key"), side, words("part"), change.get("text"), change.get("base")),
            "create": lambda: sides.create(side, words("folder"), words("name") or "Untitled", words("body")),
            "create_folder": lambda: sides.create_folder(side, words("folder")),
            "place": lambda: sides.place(words("key"), side, change.get("folder"), change.get("name")),
            "delete": lambda: sides.delete(words("key"), side),
            "paste": lambda: sides.paste(side, words("type"), words("content"), words("name")),
            "copy": lambda: sides.copy(listed("keys"), source, listed("parts")),
            "copy_passage": lambda: sides.copy_passage(words("key"), source, words("before"), words("passage"),
                                                       words("after"), words("base")),
            "copy_kind": lambda: sides.copy_kind(words("kind"), source),
            "copy_all": sides.copy_all,
            "leave": lambda: sides.leave(listed("keys")),
            "stop_leaving": lambda: sides.stop_leaving(listed("keys")),
            "keep_page": lambda: self.keep_page(sides, words("address"), words("folder")),
            "undo": sides.undo, "redo": sides.redo}
        operation = operations.get(words("operation"))
        if operation is None:
            raise kb_module.Invalid(f"The KB has no operation “{words('operation')}”.")
        return operation()

    def keep_page(self, sides: KBSides, address: str, folder: str) -> dict:
        elsewhere = page_data.PROJECT_ADDRESS.fullmatch(address)
        if elsewhere is None:
            return sides.keep_page(self.store.root, address, folder)
        for root in page_data.projects():
            if page_data.project_id(root) == elsewhere[1]:
                return sides.keep_page(root, elsewhere[2], folder)
        raise kb_module.Changed("The project of this page is no longer on this computer.")

