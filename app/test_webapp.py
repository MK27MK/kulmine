"""What kulmine's web app serves: its screens, the project's pages and the KB. Run with
`python3 -m unittest`."""

from __future__ import annotations

import os as _os
import tempfile as _tempfile

# No test reaches the user's embedding server or model: kulmine's cache points to an empty folder.
_CACHE = _tempfile.TemporaryDirectory()
_os.environ["KULMINE_CACHE"] = _CACHE.name

import contextlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import page_data  # noqa: E402
import webapp  # noqa: E402
import kb  # noqa: E402


class AppCase(unittest.TestCase):
    """A running web app on a project and a KB in a temporary folder, for its test cases."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name).resolve()
        self.root = base / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".kulmine" / "pages" / "plan").mkdir(parents=True)
        (self.root / ".kulmine" / "pages" / "plan" / "checkout.html").write_text(
            '<!doctype html><title>Ship the new checkout</title>')
        webapp.page_data.HOME = base / "state"
        self.kb = base / "Notes"
        (self.kb / "Finance" / "Quant").mkdir(parents=True)
        (self.kb / "Finance" / "Quant" / "Sharpe ratio.md").write_text("Return over volatility.")
        (self.kb / ".obsidian").mkdir()
        kb.CONFIG = base / "config" / "config.json"
        kb.OBSIDIAN_CONFIGS = [base / "obsidian" / "obsidian.json"]
        kb.OBSIDIAN_CONFIGS[0].parent.mkdir()
        kb.OBSIDIAN_CONFIGS[0].write_text(json.dumps({"vaults": {
            "a1": {"path": str(base / "Gone"), "ts": 3}, "b2": {"path": str(self.kb), "ts": 2, "open": True}}}))
        webapp.Handler.project = webapp.glossary.Project(self.root)
        webapp.Handler.store = webapp.approvals.Store(self.root)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler)
        # The server looks for a shutdown at every poll: with the default half second, each test would end by waiting for it.
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()

    def get(self, path: str) -> tuple[int, str]:
        try:
            with urllib.request.urlopen(self.url + path) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def post(self, path: str, body: dict) -> tuple[int, dict]:
        request = urllib.request.Request(self.url + path, json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "X-Kulmine-App": "1"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)


class WebApp(AppCase):
    def test_every_screen_is_served_with_the_navigation(self) -> None:
        for screen, title in [("/", "Pages"), ("/context", "Context"), ("/glossary", "Context"), ("/kb", "KB"),
                              ("/architecture", "Architecture"), ("/settings", "Architecture"), ("/review", "Context"),
                              ("/vault", "KB"), ("/flow", "Architecture")]:
            status, page = self.get(screen)
            self.assertEqual(status, 200, screen)
            self.assertIn(f"<title>{title}</title>", page)
            self.assertIn('<script src="/nav.js">', page)
        for script in webapp.SCRIPTS:
            status, script_source = self.get(script)
            self.assertEqual(status, 200, script)
            for imported in re.findall(r'\b(?:from|import\()\s*"(/[a-z_]+\.js)"', script_source):
                self.assertIn(imported, webapp.SCRIPTS, script)
        for style in webapp.STYLES:
            with urllib.request.urlopen(self.url + style) as response:
                self.assertEqual(response.headers.get_content_type(), "text/css", style)
        self.assertEqual(self.get("/favicon.ico")[0], 204)

    def test_the_version_of_the_app_changes_with_a_screen_and_waits_for_a_server_with_the_new_code(self) -> None:
        def version() -> str | None:
            return json.loads(self.get("/api/ping")[1])["web_app"]
        screens = Path(self.folder.name) / "screens"
        screens.mkdir()
        (screens / "home.html").write_text("")
        with mock.patch.object(webapp, "HERE", screens), mock.patch.object(webapp, "VERSION", webapp.loaded_version()):
            earlier_version = version()
            self.assertEqual(version(), earlier_version)
            (screens / "home.css").write_text("")
            self.assertNotIn(version(), (None, earlier_version))
            with mock.patch.object(webapp, "loaded_version", return_value="newer"):
                self.assertIsNone(version())

    def test_the_pages_screen_lists_the_project_pages_and_serves_them(self) -> None:
        pages = json.loads(self.get("/api/pages")[1])["pages"]
        self.assertEqual([(p["path"], p["type"], p["title"]) for p in pages],
                         [("plan/checkout.html", "plan", "Ship the new checkout")])
        served_page = self.get("/pages/plan/checkout.html")[1]
        self.assertIn("Ship the new checkout", served_page)
        self.assertEqual(served_page.count('import("/page_tools.js")'), 1)
        self.assertEqual(self.get("/pages/../../.git/config")[0], 404)

    def test_a_page_shows_the_files_of_its_own_folder_and_the_screen_lists_the_page_alone(self) -> None:
        plans = self.root / ".kulmine" / "pages" / "plan"
        site = plans / "checkout.files" / "site"
        site.mkdir(parents=True)
        (site / "index.html").write_text("<!doctype html><title>Shop</title><body>Bread")
        (site / "bread.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        (plans / "gone.files").mkdir()
        (plans / "gone.files" / "a.svg").write_text("<svg/>")
        self.assertEqual([page["path"] for page in webapp.pages(self.root)], ["plan/checkout.html"])
        self.assertEqual(self.get("/pages/plan/checkout.files/site/index.html")[1], "<!doctype html><title>Shop</title><body>Bread")
        self.assertEqual(self.get("/pages/plan/checkout.files/site/bread.svg")[0], 200)
        for address in ("plan/checkout.files/site/none.svg", "plan/gone.files/a.svg", "plan/checkout.files/../../../../.git/config"):
            self.assertEqual(self.get(f"/pages/{urllib.parse.quote(address, safe='')}")[0], 404, address)

    def test_the_tools_load_at_the_start_of_the_body_or_at_the_end_of_a_page_without_one(self) -> None:
        page = self.root / ".kulmine" / "pages" / "plan" / "checkout.html"
        head = '<head><script>const example = "<body>";</script></head>'
        for before, after in [(f'{head}<BODY class="wide">', "<main>Pay later</main></body>"), ("<main>Pay later</main>", "")]:
            page.write_text(before + after)
            self.assertEqual(self.get("/pages/plan/checkout.html")[1], before + webapp.TOOLS_TAG.decode() + after)

    def source_by_script_of_a_page(self) -> dict[str, str]:
        source_by_script, waiting = {}, {"/page_tools.js", "/terms.js"}
        while waiting:
            script = waiting.pop()
            status, source_by_script[script] = self.get(script)
            self.assertEqual(status, 200, script)
            waiting |= set(re.findall(r'(?:from |import\()"(/[a-z_]+\.js)"', source_by_script[script])) - set(source_by_script)
        return source_by_script

    def test_every_script_a_page_loads_is_served_with_the_scripts_it_imports(self) -> None:
        loaded = set(self.source_by_script_of_a_page())
        self.assertTrue({"/comments.js", "/later.js", "/page_markdown.js", "/note_editor.js", "/folder_picker.js"} <= loaded, loaded)

    def test_kulmine_puts_its_elements_beside_the_body_of_a_page(self) -> None:
        """Inside a body laid out in columns they would change the page's layout, and the page's layout would move them."""
        inside = r'document\.body\??\.(append|prepend|insertBefore|insertAdjacent\w+\("(afterbegin|beforeend))'
        for script, source in {"the tag": webapp.TOOLS_TAG.decode(), **self.source_by_script_of_a_page()}.items():
            self.assertNotRegex(source, inside, script)

    def test_a_page_in_the_folder_of_a_renamed_type_shows_among_those_of_the_new_type(self) -> None:
        old_folder = self.root / ".kulmine" / "pages" / "domain-expansion"
        old_folder.mkdir()
        (old_folder / "sharpe.html").write_text("<!doctype html><title>What the Sharpe ratio measures</title>")
        listed = json.loads(self.get("/api/pages")[1])["pages"]
        self.assertEqual({page["path"]: page["type"] for page in listed},
                         {"plan/checkout.html": "plan", "domain-expansion/sharpe.html": "self-improvement"})
        self.assertEqual(self.get("/pages/domain-expansion/sharpe.html")[0], 200)

    def test_the_architecture_turns_the_pieces_of_kulmine_on_and_off(self) -> None:
        config = self.root / ".kulmine" / "config.json"
        config.write_text('{"language": "it"}')

        def switch_of_commits(answer: dict) -> bool:
            return next(part["switch"]["is_on"] for layer in answer["layers"] for part in layer["parts"] if part["name"] == "Commits")

        self.assertTrue(switch_of_commits(json.loads(self.get("/api/architecture")[1])))
        status, changed = self.post("/api/switches", {"key": "layer:git", "is_on": False})
        self.assertEqual((status, switch_of_commits(changed["map"]), changed["earlier"]), (200, False, {"layer:git": None}))
        self.assertEqual(json.loads(config.read_text()), {"language": "it", "settings": {"layer:git": "off"}})
        status, undone = self.post("/api/switches", {"choices": changed["earlier"]})
        self.assertEqual((status, switch_of_commits(undone["map"]), undone["earlier"]), (200, True, {"layer:git": "off"}))
        self.assertEqual(json.loads(config.read_text()), {"language": "it"})
        self.assertEqual(self.post("/api/switches", {"key": "telemetry", "is_on": False})[0], 400)

    def test_the_architecture_picks_the_option_of_a_part(self) -> None:
        config = self.root / ".kulmine" / "config.json"
        status, changed = self.post("/api/switches", {"setting": "manual_steps", "option": "never"})
        self.assertEqual((status, changed["earlier"]), (200, {"manual_steps": None}))
        self.assertEqual(json.loads(config.read_text()), {"settings": {"manual_steps": "never"}})
        self.assertEqual(self.post("/api/switches", {"setting": "manual_steps", "option": "sometimes"})[0], 400)

    def test_the_architecture_says_why_the_choices_cannot_be_read(self) -> None:
        self.assertEqual(json.loads(self.get("/api/architecture")[1])["problem"], "")
        (self.root / ".kulmine" / "config.json").write_text("{")
        status, page = self.get("/api/architecture")
        self.assertEqual(status, 200)
        self.assertIn("config.json", json.loads(page)["problem"])
        self.assertEqual(self.post("/api/switches", {"key": "all", "is_on": False})[0], 400)

    def test_choices_saved_at_the_same_moment_are_all_kept(self) -> None:
        keys = ["commits", "commit_notes", "push_check", "part:chat", "layer:verification", "skills/pages/SKILL.md"]
        config = self.root / ".kulmine" / "config.json"
        for _ in range(20):
            windows = [threading.Thread(target=self.post, args=("/api/switches", {"key": key, "is_on": False})) for key in keys]
            for window in windows:
                window.start()
            for window in windows:
                window.join()
            self.assertEqual(json.loads(config.read_text(encoding="utf-8")), {"settings": dict.fromkeys(keys, "off")})
            config.unlink()

    def test_a_request_without_a_json_object_gets_a_reason(self) -> None:
        paths = ("/api/switches", "/api/page-data", "/api/pages/rename", "/api/context/delete", "/api/kb/connect")
        for path in paths:
            for body in ([], "off", None, 5):
                status, answer = self.post(path, body)
                self.assertEqual((status, answer), (400, {"error": "The request must hold a JSON object."}), (path, body))

    def test_the_command_opens_the_setup_also_by_the_name_of_the_screen_it_joined(self) -> None:
        for screen, address in (("architecture#setup", "architecture#setup"), ("architecture#setup/linear", "architecture#setup/linear"),
                                ("settings", "architecture#setup"), ("settings#linear", "architecture#setup/linear")):
            with self.subTest(screen), mock.patch.object(webapp, "address", return_value="http://127.0.0.1:1/"), \
                    contextlib.redirect_stdout(io.StringIO()) as printed:
                self.assertEqual(webapp.main(["open", screen, "--root", str(self.root), "--no-open"]), 0)
                self.assertEqual(printed.getvalue(), f"Architecture of {self.root.name}: http://127.0.0.1:1/{address}\n")

    def test_an_address_of_the_settings_leads_to_the_setup_and_leaves_its_form_to_the_browser(self) -> None:
        """A browser adds the `#` of the old address to a new one without any."""
        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *_: object) -> None:
                return None

        with self.assertRaises(urllib.error.HTTPError) as answer:
            urllib.request.build_opener(Stay).open(self.url + "/settings")
        self.assertEqual((answer.exception.code, answer.exception.headers["Location"]), (302, "/architecture?setup"))

    def test_the_pages_screen_renames_deletes_and_restores_a_page(self) -> None:
        page = self.root / ".kulmine" / "pages" / "plan" / "checkout.html"
        modified_seconds = page.stat().st_mtime
        status, response_body = self.post("/api/pages/rename", {"path": "plan/checkout.html", "title": "Checkout <v2>"})
        self.assertEqual(status, 200)
        self.assertEqual(response_body["pages"][0]["title"], "Checkout <v2>")
        self.assertIn("<title>Checkout &lt;v2&gt;</title>", page.read_text())
        self.assertEqual(page.stat().st_mtime, modified_seconds)
        self.assertEqual(self.post("/api/pages/rename", {"path": "plan/checkout.html", "title": "  "})[0], 400)
        status, response_body = self.post("/api/pages/delete", {"path": "plan/checkout.html"})
        self.assertEqual(response_body["pages"], [])
        self.assertFalse(page.exists())
        self.assertEqual(self.post("/api/pages/delete", {"path": "../../.git/config"})[0], 404)
        self.assertEqual(self.post("/api/pages/restore", {"path": "../../../config/config.json"})[0], 400)
        status, response_body = self.post("/api/pages/restore", {"path": "plan/checkout.html"})
        self.assertEqual([entry["path"] for entry in response_body["pages"]], ["plan/checkout.html"])
        self.assertTrue(page.exists())

    def test_the_pinned_pages_come_first_and_keep_their_pin(self) -> None:
        def listed(response_body: dict) -> list[tuple[str, bool]]:
            return [(page["path"], page["is_pinned"]) for page in response_body["pages"]]

        def pin(path: str, is_pinned: bool = True) -> list[tuple[str, bool]]:
            status, response_body = self.post("/api/pages/pin", {"path": path, "is_pinned": is_pinned})
            self.assertEqual((status, response_body["correction"]), (200, ""))
            return listed(response_body)

        pages_folder = self.root / ".kulmine" / "pages"
        for age_seconds, name in enumerate(("new", "middle", "old")):
            page = pages_folder / f"{name}.html"
            page.write_text(f"<!doctype html><title>{name}</title>")
            os.utime(page, (2_000_000_000 - age_seconds,) * 2)
        plan = "plan/checkout.html"
        self.assertEqual(pin("old.html"), [("old.html", True), ("new.html", False), ("middle.html", False), (plan, False)])
        both_pinned = [("middle.html", True), ("old.html", True), ("new.html", False), (plan, False)]
        self.assertEqual(pin("middle.html"), both_pinned)
        self.assertEqual(listed(self.post("/api/pages/rename", {"path": "old.html", "title": "Oldest"})[1]), both_pinned)
        self.post("/api/pages/delete", {"path": "old.html"})
        self.assertEqual(listed(self.post("/api/pages/restore", {"path": "old.html"})[1]), both_pinned)
        self.assertEqual(listed(json.loads(self.get("/api/pages")[1])), both_pinned)
        self.assertEqual([page["path"] for page in webapp.pages(self.root)][:3], ["new.html", "middle.html", "old.html"])
        self.assertEqual(pin("old.html", is_pinned=False)[0:2], [("middle.html", True), ("new.html", False)])
        self.assertEqual(self.post("/api/pages/pin", {"path": "../../.git/config", "is_pinned": True})[0], 404)

    def test_a_page_git_ignores_shows_beside_a_page_of_the_same_name(self) -> None:
        local_page = self.root / ".kulmine" / "local" / "plan" / "checkout.html"
        local_page.parent.mkdir(parents=True)
        local_page.write_text("<!doctype html><title>Pay later</title>")

        def title_by_path(response_body: dict) -> dict[str, str]:
            return {page["path"]: page["title"] for page in response_body["pages"]}

        both = {"@local/plan/checkout.html": "Pay later", "plan/checkout.html": "Ship the new checkout"}
        listed = json.loads(self.get("/api/pages")[1])
        self.assertEqual(title_by_path(listed), both)
        self.assertEqual({page["type"] for page in listed["pages"]}, {"plan"})
        self.assertIn("Pay later", self.get("/pages/%40local/plan/checkout.html")[1])
        self.assertEqual(self.get("/pages/@local/../pages/plan/checkout.html")[0], 404)
        self.post("/api/page-data", {"page": "@local/plan/checkout.html", "collection": "comments", "operation": "set",
                                     "id": "c1", "doc": {"text": "Why later?"}})
        self.assertEqual(list(page_data.read(local_page)), ["comments"])
        self.assertEqual(page_data.read(self.root / ".kulmine/pages/plan/checkout.html"), {})
        deleted = self.post("/api/pages/delete", {"path": "@local/plan/checkout.html"})[1]
        self.assertEqual(title_by_path(deleted), {"plan/checkout.html": "Ship the new checkout"})
        self.assertEqual(title_by_path(self.post("/api/pages/restore", {"path": "@local/plan/checkout.html"})[1]), both)
        self.assertTrue(local_page.is_file())
        with mock.patch.object(webapp, "start", return_value=0) as start:
            webapp.main(["open", str(local_page), "--root", str(self.root), "--no-open"])
        self.assertEqual(start.call_args.args[1], "pages/@local/plan/checkout.html")

    def commented_places(self, side: str) -> list[tuple[str, str]]:
        return [(thread["path"], thread["key"])
                for thread in json.loads(self.get(f"/api/review/comments?side={side}")[1])["threads"]]

    def test_each_review_screen_gets_the_comments_on_its_own_files_and_takes_a_deleted_one_back(self) -> None:
        (self.root / "README.md").write_text("# Shop\n\nSells shoes.\n")
        (self.root / "CLAUDE.md").write_text("# Rules\n\nPrices are in cents.\n")
        (self.root / "GLOSSARY.md").write_text("# Shop\n\n## Language\n\n**Order**:\nA paid basket.\n")
        for path, key in [("README.md", "Shop"), ("CLAUDE.md", "Rules")]:
            self.assertEqual(self.post("/api/review/comment", {"path": path, "key": key, "text": "Why?"})[0], 200)
        self.assertEqual(self.post("/api/glossary/comment", {"term": "Order", "text": "Why?"})[0], 200)
        for side, api, place in [("harness", "review", ("CLAUDE.md", "Rules")), ("context", "review", ("README.md", "Shop")),
                                 ("context", "glossary", ("GLOSSARY.md", "Order"))]:
            places = self.commented_places(side)
            self.assertIn(place, places)
            comment = next(thread for thread in json.loads(self.get(f"/api/review/comments?side={side}")[1])["threads"]
                           if (thread["path"], thread["key"]) == place)
            self.assertEqual(self.post(f"/api/{api}/resolve", {"id": comment["id"], "delete": True})[0], 200)
            self.assertEqual(self.commented_places(side), [other for other in places if other != place])
            self.assertEqual(self.post(f"/api/{api}/restore-comment", {"comment": comment})[0], 200)
            self.assertCountEqual(self.commented_places(side), places)
        self.assertEqual(self.commented_places("harness"), [("CLAUDE.md", "Rules")])

    def test_the_context_screen_deletes_and_restores_a_markdown_file(self) -> None:
        notes = self.root / "docs" / "notes.md"
        notes.parent.mkdir()
        notes.write_text("# Notes\n\nShip on Fridays.\n")
        status, answer = self.post("/api/context/delete", {"path": "docs/notes.md"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["files"], [])
        self.assertFalse(notes.exists())
        for refused in ("docs/notes.md", "../../config/config.json", ".git/config"):
            self.assertEqual(self.post("/api/context/delete", {"path": refused})[0], 400, refused)
        self.assertEqual(self.post("/api/context/restore", {"path": "../state/servers/x.md"})[0], 400)
        status, answer = self.post("/api/context/restore", {"path": "docs/notes.md"})
        self.assertEqual([file["path"] for file in answer["files"]], ["docs/notes.md"])
        self.assertEqual(notes.read_text(), "# Notes\n\nShip on Fridays.\n")
        self.assertEqual(self.post("/api/context/restore", {"path": "docs/notes.md"})[0], 400)

    def test_a_page_takes_back_a_comment_until_the_agent_answers(self) -> None:
        def save(collection: str, operation: str, doc_id: str | None = None, doc: dict | None = None) -> tuple[int, dict]:
            return self.post("/api/page-data", {"page": "plan/checkout.html", "collection": collection, "operation": operation, "id": doc_id, "doc": doc})

        comment_id = save("comments", "add", doc={"text": "why?", "at": "2026-01-01T10:00:00Z"})[1]["id"]
        self.assertEqual(save("comments", "take_back", comment_id)[1]["collections"]["comments"], {})
        comment_id = save("comments", "add", doc={"text": "why?", "at": "2026-01-01T10:00:00Z"})[1]["id"]
        save("replies", "add", doc={"comment": comment_id, "role": "agent", "text": "Because", "at": "2026-01-01T10:01:00Z"})
        self.assertEqual(save("comments", "take_back", comment_id)[0], 400)
        reply_id = save("replies", "add", doc={"comment": comment_id, "role": "user", "text": "And then?", "at": "2026-01-01T10:02:00Z"})[1]["id"]
        self.assertEqual(save("replies", "take_back", reply_id)[0], 200)

    def test_a_page_saves_its_reply_for_the_agent(self) -> None:
        reply = {"page": "plan/checkout.html", "collection": "replies", "id": "latest", "operation": "set",
                 "doc": {"text": "- Payment: keep"}}
        status, answer = self.post("/api/page-data", reply)
        self.assertEqual((status, answer["collections"]), (200, {"replies": {"latest": {"text": "- Payment: keep"}}}))
        status, added_comment = self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "comments",
                                                      "operation": "add", "doc": {"text": "why?"}})
        comment_id = added_comment["id"]
        self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "comments", "id": comment_id,
                                     "operation": "update", "doc": {"n": 3}})
        stored = json.loads(self.get("/api/page-data?page=plan/checkout.html")[1])
        self.assertEqual(stored["collections"]["comments"], {comment_id: {"text": "why?", "n": 3}})
        self.assertEqual(self.post("/api/page-data", {**reply, "page": "../../.git/config.html"})[0], 404)
        self.assertEqual(self.get("/api/page-data?page=plan/missing.html")[0], 404)
        page = self.root / ".kulmine" / "pages" / "plan" / "checkout.html"
        self.assertEqual(page_data.read(page)["replies"]["latest"]["text"], "- Payment: keep")
        self.assertEqual(stored["file"], page.as_uri())
        forged = urllib.request.Request(self.url + "/api/page-data", json.dumps(reply).encode(), method="POST",
                                        headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(forged)
        self.assertEqual(refused.exception.code, 403)

    def test_the_app_lists_the_passages_marked_for_later_on_every_page(self) -> None:
        def marked() -> dict:
            return {page["path"]: page["marks"] for page in json.loads(self.get("/api/marks")[1])["pages"]}

        def change(page: str, operation: str, mark: dict | None) -> None:
            status, _ = self.post("/api/page-data", {"page": page, "collection": "later", "id": "m1", "operation": operation,
                                                     "doc": mark})
            self.assertEqual(status, 200)

        (self.root / ".kulmine" / "pages" / "refunds.html").write_text("<!doctype html><title>How refunds work</title>")
        (self.root / ".kulmine" / "pages" / "unmarked.html").write_text("<!doctype html><title>Prices</title>")
        self.assertEqual(marked(), {})
        fee, deadline = {"kind": "paragraph", "quote": "The fee is 2%."}, {"kind": "entry", "quote": "Thirty days"}
        change("plan/checkout.html", "set", fee)
        change("refunds.html", "set", deadline)
        self.assertEqual(marked(), {"plan/checkout.html": {"m1": fee}, "refunds.html": {"m1": deadline}})
        titles = {page["title"] for page in json.loads(self.get("/api/marks")[1])["pages"]}
        self.assertEqual(titles, {"Ship the new checkout", "How refunds work"})
        # A page in the trash takes its marks along, and an undo brings them back.
        self.post("/api/pages/delete", {"path": "refunds.html"})
        self.assertEqual(list(marked()), ["plan/checkout.html"])
        self.post("/api/pages/restore", {"path": "refunds.html"})
        change("plan/checkout.html", "delete", None)
        self.assertEqual(list(marked()), ["refunds.html"])

    def test_the_agent_reads_and_answers_a_page_from_the_command_line(self) -> None:
        page = self.root / ".kulmine" / "pages" / "plan" / "checkout.html"
        env = {**os.environ, "KULMINE_APP_HOME": str(webapp.page_data.HOME)}
        command = [sys.executable, str(HERE / "page_data.py")]
        put = subprocess.run([*command, "put", str(page), "replies", "-", '{"role": "agent", "text": "Done."}'],
                             env=env, capture_output=True, text=True, check=True)
        printed = subprocess.run([*command, "data", str(page), "replies"], env=env, capture_output=True, text=True,
                                 check=True)
        self.assertEqual(json.loads(printed.stdout), {put.stdout.strip(): {"role": "agent", "text": "Done."}})

    def test_the_architecture_screen_takes_comments(self) -> None:
        address = re.search(r'createStore\("([^"]+)"\)', self.get("/architecture_screen.js")[1])[1]
        status, added_comment = self.post("/api/page-data", {
            "page": address, "collection": "comments", "operation": "add",
            "doc": {"quote": "Comments", "section": "plan-self-improvement", "text": "Unclear", "at": "2026-12-20T10:00:00Z"}})
        self.assertEqual(status, 200)
        [thread] = page_data.comment_threads()
        self.assertEqual((thread["page"], thread["comment"]), (str(HERE / "architecture.html"), added_comment["id"]))
        # The address opens the comments only: a screen is no page to rename, delete or show under /pages/.
        self.assertEqual(self.post("/api/pages/rename", {"path": address, "title": "Mine"})[0], 404)
        self.assertEqual(self.get(f"/pages/{address}")[0], 404)

    def test_a_connected_kb_reads_every_note_but_the_excluded_folders(self) -> None:
        unconnected = json.loads(self.get("/api/kb")[1])
        self.assertIsNone(unconnected["kb"])
        self.assertEqual(unconnected["obsidian_folders"], [str(self.kb)])
        (self.kb / "Health").mkdir()
        (self.kb / "Health" / "Blood test.md").write_text("Private.")
        status, snapshot = self.post("/api/kb/connect", {"path": str(self.kb)})
        self.assertEqual(status, 200)
        self.assertEqual((snapshot["folders"], snapshot["excluded"], snapshot["n_of_notes"]),
                         (["Finance", "Finance/Quant", "Health"], [], 2))
        status, snapshot = self.post("/api/kb/excluded", {"folders": ["Health"]})
        self.assertEqual((status, snapshot["excluded"], snapshot["n_of_notes"]), (200, ["Health"], 1))
        self.assertEqual(kb.notes(self.kb), ["Finance/Quant/Sharpe ratio.md"])
        self.assertEqual(kb.search(self.kb, "blood test"), [])
        (self.kb / "recovery-codes.md").write_text("1234-5678")
        self.assertEqual(self.post("/api/kb/excluded", {"folders": ["Health", "recovery-codes.md"]})[1]["n_of_notes"], 1)
        self.assertEqual(kb.search(self.kb, "recovery codes"), [])
        self.post("/api/kb/excluded", {"folders": ["Health"]})
        (self.kb / "recovery-codes.md").unlink()
        for refused in (["../etc"], [".obsidian"], ["Missing"]):
            self.assertEqual(self.post("/api/kb/excluded", {"folders": refused})[0], 400, refused)
        self.assertEqual(kb.notes(self.kb, "Health"), [])
        self.assertEqual(kb.lint(self.kb, "Health")["n_of_notes"], 0)
        answer = self.post("/api/kb/terms", {"terms": [{"name": "Blood test", "folder": "Health"}]})[1]
        self.assertEqual(answer["folders"], ["Finance", "Finance/Quant"])
        self.assertEqual((answer["terms"][0]["exists"], answer["terms"][0]["path"]), (False, "Blood test.md"))
        self.assertEqual(self.post("/api/kb/excluded", {"folders": []})[1]["n_of_notes"], 2)

    def test_an_excluded_folder_stays_private_however_the_list_spells_it(self) -> None:
        self.add_notes("Diary/Monday.md")
        (self.kb / kb.EXCLUDED).write_text(json.dumps({"folders": ["diary"]}))
        self.assertEqual(kb.excluded(self.kb), ["Diary"])
        self.assertEqual(kb.notes(self.kb), ["Finance/Quant/Sharpe ratio.md"])
        link = {"target": "diary/Tuesday", "note": "Finance/Quant/Sharpe ratio.md"}
        self.assertEqual(self.post("/api/kb/link", link)[1],
                         {"refused": "Tuesday is in Diary, a private folder."})
        kelly, = self.post("/api/kb/terms", {"terms": [{"name": "Kelly", "folder": "diary"}]})[1]["terms"]
        self.assertEqual(kelly["path"], "Kelly.md")

    def test_a_term_links_to_its_note_or_proposes_one(self) -> None:
        self.assertIn("kulmine-terms", self.get("/terms.js")[1])
        self.assertIn("export function showNote", self.get("/note_preview.js")[1])
        self.assertIn("export function createNoteEditor", self.get("/note_editor.js")[1])
        self.assertIn("export function openFolderPicker", self.get("/folder_picker.js")[1])
        terms = {"terms": [{"name": "Sharpe Ratio", "folder": "Finance"},
                           {"name": "Sortino ratio", "aliases": ["Sortino"], "folder": "Finance/Quant"},
                           {"name": "Drawdown", "folder": "../outside"}]}
        self.assertEqual(self.post("/api/kb/terms", terms), (200, {"kb": None, "terms": []}))
        kb.connect(str(self.kb))
        sharpe, sortino, drawdown = self.post("/api/kb/terms", terms)[1]["terms"]
        self.assertEqual((sharpe["exists"], sharpe["path"], sharpe["content"]),
                         (True, "Finance/Quant/Sharpe ratio.md", "Return over volatility."))
        self.assertEqual(sharpe["url"], "/kb#Finance/Quant/Sharpe%20ratio.md")
        self.assertEqual(sharpe["breadcrumb"], ["Finance", "Quant", "Sharpe ratio"])
        self.assertEqual((sortino["exists"], sortino["path"], sortino["url"]), (False, "Finance/Quant/Sortino ratio.md", None))
        self.assertEqual(drawdown["path"], "Drawdown.md")

        status, saved = self.post("/api/kb/note", {"path": sortino["path"], "content": "Downside only.", "base": None})
        self.assertEqual((status, saved["exists"]), (200, True))
        self.assertEqual((self.kb / "Finance" / "Quant" / "Sortino ratio.md").read_text(), "Downside only.")
        self.assertEqual(self.post("/api/kb/note", {"path": sortino["path"], "content": "x", "base": None})[0], 409)
        status, _ = self.post("/api/kb/note", {"path": sharpe["path"], "content": "Excess return over volatility.",
                                                   "base": "Return over volatility."})
        self.assertEqual(status, 200)
        self.assertEqual((self.kb / sharpe["path"]).read_text(), "Excess return over volatility.")
        for path in ["../escape.md", ".obsidian/app.md", "Finance/notes.txt", ""]:
            self.assertEqual(self.post("/api/kb/note", {"path": path, "content": "x", "base": None})[0], 400, path)

    def test_a_title_finds_the_note_saved_without_the_characters_obsidian_refuses(self) -> None:
        kb.connect(str(self.kb))

        def look_up() -> dict:
            return self.post("/api/kb/terms", {"terms": [{"name": "Is a ratio of 2 good?", "folder": "Finance"}]})[1]["terms"][0]

        proposed = look_up()
        self.assertEqual((proposed["exists"], proposed["path"]), (False, "Finance/Is a ratio of 2 good.md"))
        self.post("/api/kb/note", {"path": proposed["path"], "content": "After few attempts.", "base": None})
        found = look_up()
        self.assertEqual((found["exists"], found["path"], found["content"]), (True, proposed["path"], "After few attempts."))
        # A note that carries the exact title wins over the one with the same letters.
        for file_name in ("Issue #12.md", "Issue 12.md"):
            (self.kb / file_name).write_text(file_name)
        issue, = self.post("/api/kb/terms", {"terms": [{"name": "Issue #12"}]})[1]["terms"]
        self.assertEqual(issue["path"], "Issue #12.md")

    def add_notes(self, *notes: str) -> None:
        """Notes whose content is their own path, in a connected KB."""
        kb.connect(str(self.kb))
        for note in notes:
            (self.kb / note).parent.mkdir(parents=True, exist_ok=True)
            (self.kb / note).write_text(note)

    def test_a_link_opens_the_note_obsidian_opens(self) -> None:
        self.add_notes("Finance/Overfitting.md", "Finance/Quant/Overfitting.md", "Learning/Models/Overfitting.md",
                       "Learning/Models/Folds.md", "Volatility.md", "Finance/Quant/Volatility.md", "Finance/v1.2.md")

        def opened(target: str, linking_note: str = "Finance/Quant/Sharpe ratio.md") -> str:
            status, note = self.post("/api/kb/link", {"target": target, "note": linking_note})
            self.assertEqual((status, note["exists"], note["content"]), (200, True, note["path"]), target)
            return note["path"]

        # Of three namesakes: the one under the linking note's folder, or else the one with the shortest path.
        self.assertEqual(opened("overfitting"), "Finance/Quant/Overfitting.md")
        self.assertEqual(opened("Overfitting", "Learning/Models/Folds.md"), "Learning/Models/Overfitting.md")
        self.assertEqual(opened("Overfitting", "Volatility.md"), "Finance/Overfitting.md")
        # A note at the KB's root wins over a namesake beside the linking note.
        self.assertEqual(opened("Volatility"), "Volatility.md")
        self.assertEqual(opened("Models/Overfitting.md"), "Learning/Models/Overfitting.md")
        self.assertEqual(opened("/Finance/Overfitting"), "Finance/Overfitting.md")
        self.assertEqual(opened("../Overfitting"), "Finance/Overfitting.md")
        self.assertEqual(opened("./Volatility"), "Finance/Quant/Volatility.md")
        self.assertEqual(opened("v1.2"), "Finance/v1.2.md")

    def test_an_accent_matches_in_both_its_unicode_forms(self) -> None:
        # NFC writes "à" as one character, NFD as the letter followed by its accent, like the file names of an older Mac.
        composed, decomposed = (unicodedata.normalize(form, "Città") for form in ("NFC", "NFD"))
        self.add_notes(f"{decomposed}/{decomposed} ideale.md", f"{composed} alta.md")
        (self.kb / "Mappe.md").write_text(f"[[{composed} ideale]], [[{composed}/{composed} ideale]], [[{decomposed} alta]]")
        for target, note in ((f"{composed} ideale", f"{decomposed}/{decomposed} ideale.md"),
                             (f"{composed}/{composed} ideale", f"{decomposed}/{decomposed} ideale.md"),
                             (f"{decomposed} alta", f"{composed} alta.md")):
            self.assertEqual(self.post("/api/kb/link", {"target": target, "note": "Mappe.md"})[1]["content"], note)
        self.assertEqual(kb.lint(self.kb)["unresolved"], {})

        terms = {"terms": [{"name": f"{composed} ideale"}, {"name": "Utopia", "folder": composed}]}
        ideal_city, utopia = self.post("/api/kb/terms", terms)[1]["terms"]
        self.assertEqual(ideal_city["content"], f"{decomposed}/{decomposed} ideale.md")
        self.assertEqual(ideal_city["breadcrumb"], [composed, f"{composed} ideale"])
        self.assertEqual(utopia["path"], f"{decomposed}/Utopia.md")
        self.assertEqual(kb.search(self.kb, f"{composed} ideale")[0]["path"], f"{decomposed}/{decomposed} ideale.md")

        (self.kb / "Carte").mkdir()
        (self.kb / "Carte" / f"{decomposed}.png").write_bytes(b"\x89PNG")
        self.assertIsNotNone(kb.embed_file(self.kb, "Mappe.md", f"{composed}.png"))

    def test_a_link_to_a_missing_note_proposes_the_path_obsidian_creates(self) -> None:
        self.add_notes("Finance/Volatility.md")
        settings = self.kb / ".obsidian" / "app.json"

        def proposed(target: str) -> str:
            status, note = self.post("/api/kb/link", {"target": target, "note": "Finance/Volatility.md"})
            self.assertEqual((status, note["exists"], note["content"]), (200, False, None), target)
            return note["path"]

        self.assertEqual(proposed("Tail risk"), "Tail risk.md")
        self.assertEqual(proposed("Finance/Options/Greeks"), "Finance/Options/Greeks.md")
        self.assertEqual(proposed("../../../Risk: a draft"), "Risk a draft.md")
        settings.write_text(json.dumps({"newFileLocation": "current"}))
        self.assertEqual(proposed("Tail risk"), "Finance/Tail risk.md")
        settings.write_text(json.dumps({"newFileLocation": "folder", "newFileFolderPath": "Finance/Quant"}))
        self.assertEqual(proposed("Tail risk"), "Finance/Quant/Tail risk.md")
        settings.write_text(json.dumps({"newFileLocation": "folder", "newFileFolderPath": "Gone"}))
        self.assertEqual(proposed("Tail risk"), "Tail risk.md")

    def test_a_link_to_an_excluded_folder_or_to_a_file_says_so(self) -> None:
        self.add_notes("Health/Blood test.md", "recovery-codes.md")
        (self.kb / "Finance" / "slides.pdf").write_bytes(b"%PDF")
        kb.save_excluded(self.kb, ["Health", "recovery-codes.md"])

        def refused(target: str) -> dict:
            return self.post("/api/kb/link", {"target": target, "note": "Finance/Quant/Sharpe ratio.md"})[1]

        self.assertEqual(refused("Blood test"), {"refused": "Blood test is in Health, a private folder."})
        self.assertEqual(refused("Health/Diet"), {"refused": "Diet is in Health, a private folder."})
        self.assertEqual(refused("recovery-codes"), {"refused": "recovery-codes is private."})
        self.assertEqual(refused("slides.pdf"), {"refused": "slides.pdf is a file, not a note. Open it on the KB screen."})

    def test_the_kb_answer_lists_its_folders_for_the_folder_picker(self) -> None:
        kb.connect(str(self.kb))
        answer = self.post("/api/kb/terms", {"terms": [{"name": "Kelly", "folder": "Finance"}]})[1]
        self.assertEqual((answer["name"], answer["folders"]), ("Notes", ["Finance", "Finance/Quant"]))

    def test_a_note_moves_to_another_folder_only_when_saved(self) -> None:
        kb.connect(str(self.kb))
        old = "Finance/Quant/Sharpe ratio.md"
        moved = {"path": "Finance/Risk/Sharpe ratio.md", "content": "Return over volatility.",
                 "base": "Return over volatility.", "from": old}
        status, saved = self.post("/api/kb/note", moved)
        self.assertEqual((status, saved["path"]), (200, "Finance/Risk/Sharpe ratio.md"))
        self.assertFalse((self.kb / old).exists())
        self.assertEqual((self.kb / "Finance" / "Risk" / "Sharpe ratio.md").read_text(), "Return over volatility.")
        self.assertRegex(kb.log_entries(self.kb, 1)[0], r"\] move \| Finance/Risk/Sharpe ratio$")
        # The old path is gone now, and a new note never overwrites one already in the KB.
        self.assertEqual(self.post("/api/kb/note", moved)[0], 409)
        self.assertEqual(self.post("/api/kb/note", {"path": "Finance/Risk/Sharpe ratio.md", "content": "x",
                                                       "base": None})[0], 409)
        self.assertEqual(self.post("/api/kb/note", {**moved, "from": "../escape.md"})[0], 400)

    def test_the_app_serves_an_image_a_note_embeds_as_obsidian_finds_it(self) -> None:
        kb.connect(str(self.kb))
        (self.kb / ".obsidian" / "app.json").write_text(json.dumps({"attachmentFolderPath": "0-resources"}))
        (self.kb / "0-resources").mkdir()
        (self.kb / "0-resources" / "Screenshot 1.png").write_bytes(b"\x89PNG attached")
        (self.kb / "Finance" / "Quant" / "curve.svg").write_bytes(b"<svg/>")
        (self.kb / "Finance" / "chart.png").write_bytes(b"\x89PNG named")
        (self.kb / ".obsidian" / "hidden.png").write_bytes(b"\x89PNG hidden")
        (self.kb / "Finance" / "notes.txt").write_text("not an image")
        note = urllib.parse.quote("Finance/Quant/Sharpe ratio.md")

        def image(target: str) -> tuple[int, str, bytes]:
            try:
                with urllib.request.urlopen(f"{self.url}/api/kb/file?note={note}&target={urllib.parse.quote(target)}") as response:
                    return response.status, response.headers["Content-Type"], response.read()
            except urllib.error.HTTPError as error:
                return error.code, "", b""

        self.assertEqual(image("Screenshot 1.png"), (200, "image/png", b"\x89PNG attached"))
        self.assertEqual(image("curve.svg"), (200, "image/svg+xml", b"<svg/>"))
        self.assertEqual(image("chart.png|300"), (200, "image/png", b"\x89PNG named"))
        self.assertEqual(image("0-resources/Screenshot%201.png")[0], 200)
        for refused in ("../../config/config.json", "../hidden.png", ".obsidian/hidden.png", "hidden.png",
                        "Finance/notes.txt", "missing.png", "/etc/hosts"):
            self.assertEqual(image(refused), (204, "text/plain; charset=utf-8", b""), refused)

    def test_the_app_serves_the_images_of_the_project_alone(self) -> None:
        outside = self.root.parent / "outside.png"
        content_by_path = {"docs/plan [1].png": b"\x89PNG plan", "docs/map.SVG": b"<svg/>", "docs/ignored.png": b"\x89PNG ignored", "docs/notes.txt": b"text",
                           "docs/page.html": b"<script></script>", ".kulmine/hidden.png": b"\x89PNG hidden", ".git/hidden.png": b"\x89PNG hidden"}
        for path, content in content_by_path.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_bytes(content)
        outside.write_bytes(b"\x89PNG outside")
        (self.root / ".gitignore").write_text("docs/ignored.png\n")
        for link, target in {"docs/inside.png": self.root / "docs" / "plan [1].png", "docs/outside.png": outside, "docs/loop.png": self.root / "docs" / "loop.png",
                             "docs/state.png": self.root / ".kulmine" / "hidden.png", "docs/named.png": self.root / "docs" / "notes.txt"}.items():
            (self.root / link).symlink_to(target)

        def image(path: str) -> tuple[int, bytes]:
            with urllib.request.urlopen(f"{self.url}/api/context/image?path={urllib.parse.quote(path)}") as response:
                return response.status, response.read()

        self.assertEqual(image("docs/plan [1].png"), (200, b"\x89PNG plan"))
        self.assertEqual(image("/docs/../docs/plan [1].png"), (200, b"\x89PNG plan"))
        self.assertEqual(image("docs/inside.png"), (200, b"\x89PNG plan"))
        for refused in ("docs/ignored.png", "docs/notes.txt", "docs/page.html", ".kulmine/hidden.png", ".git/hidden.png", ".GIT/hidden.png", "../outside.png",
                        str(outside), "docs/outside.png", "docs/loop.png", "docs/state.png", "docs/named.png", "docs/*.png", "docs", "docs/a\0.png", "missing.png", ""):
            self.assertEqual(image(refused), (204, b""), refused)

    def test_an_image_of_the_project_runs_no_script(self) -> None:
        (self.root / "map.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>fetch("/api/stop")</script></svg>')
        (self.root / "page.png").write_text("<script>alert(1)</script>")
        for path, media_type in {"map.svg": "image/svg+xml", "page.png": "image/png"}.items():
            with urllib.request.urlopen(f"{self.url}/api/context/image?path={path}") as response:
                self.assertEqual((response.headers["Content-Type"], response.headers["X-Content-Type-Options"]), (media_type, "nosniff"))
                self.assertRegex(response.headers["Content-Security-Policy"], r"^default-src 'none';.*sandbox$")
        request = urllib.request.Request(f"{self.url}/api/context/image?path=map.svg", headers={"Host": "shop.example"})
        with self.assertRaises(urllib.error.HTTPError) as refusal:
            urllib.request.urlopen(request)
        self.assertEqual(refusal.exception.code, 403)

    def test_saving_a_note_logs_it(self) -> None:
        kb.connect(str(self.kb))
        self.post("/api/kb/note", {"path": "Finance/Quant/Sortino ratio.md", "content": "Downside only.", "base": None})
        self.post("/api/kb/note", {"path": "Finance/Quant/Sharpe ratio.md", "content": "Excess return.",
                                      "base": "Return over volatility."})
        entries = kb.log_entries(self.kb, 5)
        self.assertRegex(entries[0], r"^## \[\d{4}-\d{2}-\d{2}\] learn \| Finance/Quant/Sortino ratio$")
        self.assertRegex(entries[1], r"\] revise \| Finance/Quant/Sharpe ratio$")

    def test_writes_of_a_note_edited_as_it_is_typed_log_one_revision(self) -> None:
        kb.connect(str(self.kb))
        base = "Return over volatility."
        for content in ("Excess return.", "Excess return over volatility.", "Excess return over the risk-free rate."):
            self.assertEqual(self.post("/api/kb/note", {"path": "Finance/Quant/Sharpe ratio.md", "content": content,
                                                           "base": base})[0], 200)
            base = content
        self.assertEqual(len(kb.log_entries(self.kb, 5)), 1)
        self.assertEqual((self.kb / "Finance/Quant/Sharpe ratio.md").read_text(), base)

    def test_search_ranks_the_notes_on_the_query_and_skips_stray_matches(self) -> None:
        (self.kb / "Finance" / "Sortino ratio.md").write_text("Return over downside volatility, unlike the Sharpe ratio.")
        (self.kb / "Finance" / "Risk.md").write_text("Never risk over 2% of the account on a trade.")
        (self.kb / "Finance" / "Journal.md").write_text("Wrote about volatility today.")
        found_notes = [match["path"] for match in kb.search(self.kb, "what is the sortino ratio?")]
        self.assertEqual(found_notes, ["Finance/Sortino ratio.md"])
        self.assertEqual([match["path"] for match in kb.search(self.kb, "sharpe or sortino ratio")],
                         ["Finance/Sortino ratio.md", "Finance/Quant/Sharpe ratio.md"])
        self.assertEqual(kb.search(self.kb, "volatility"), [])
        self.assertEqual(kb.search(self.kb, "the and of"), [])

    def test_search_works_beside_a_note_whose_name_is_only_a_dot(self) -> None:
        import semantic  # noqa: PLC0415

        (self.kb / "Finance" / "..md").write_text("")
        self.assertEqual([match["path"] for match in kb.search(self.kb, "sharpe ratio")], ["Finance/Quant/Sharpe ratio.md"])
        self.assertEqual(kb.breadcrumb(self.kb, "Finance/..md"), ["Finance", "."])
        self.assertEqual(semantic.sections("Finance/Risk.v2.md", "Text."), ["Finance / Risk.v2\nText."])

    def test_search_finds_a_page_kept_in_the_kb_by_the_words_a_reader_sees(self) -> None:
        (self.kb / "Finance" / "Regimes.html").write_text(
            "<title>Market regimes</title><style>.calm { color: red }</style><p>A calm week follows a calm week.</p>")
        self.assertEqual([match["path"] for match in kb.search(self.kb, "calm week")], ["Finance/Regimes.html"])
        self.assertEqual(kb.search(self.kb, "color red"), [])

    def test_search_ranks_by_words_when_the_cache_is_read_only(self) -> None:
        import semantic  # noqa: PLC0415

        cache = self.root.parent / "cache"
        python = cache / "venv" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.touch()
        cache.chmod(0o500)
        try:
            with mock.patch.multiple(semantic, CACHE=cache, VENV_PYTHON=python), \
                    mock.patch.object(semantic.subprocess, "Popen") as popen:
                found_notes = [match["path"] for match in kb.search(self.kb, "sharpe ratio")]
        finally:
            cache.chmod(0o700)
        self.assertEqual(found_notes, ["Finance/Quant/Sharpe ratio.md"])
        popen.assert_not_called()

    def test_a_message_waits_once_for_a_server_too_slow_to_answer(self) -> None:
        import semantic  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as cache, \
                mock.patch.multiple(semantic, socket_path=lambda kb_folder: Path(cache) / "s", QUERY_TIMEOUT=0.2,
                                    VENV_PYTHON=Path(sys.executable), paused_until=0.0), \
                mock.patch.object(semantic, "start_server") as start_server, \
                socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as slow_server:
            try:
                slow_server.bind(str(semantic.socket_path(self.kb)))
            except PermissionError:
                self.skipTest("the sandbox of Claude Code blocks Unix sockets")
            slow_server.listen()
            started_at = time.monotonic()
            answers = [semantic.query(self.kb, "sharpe", index=index) for index in ("kb", "ai")]
            waited_seconds = time.monotonic() - started_at
        self.assertEqual(answers, [None, None])
        self.assertLess(waited_seconds, 0.35)
        start_server.assert_not_called()

    def test_a_search_server_no_one_asks_ends(self) -> None:
        import semantic  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as cache, \
                mock.patch.multiple(semantic, socket_path=lambda kb_folder: Path(cache) / "s", IDLE_SECONDS=0.1,
                                    starting_marker=lambda kb_folder: Path(cache) / "starting", Indexes=mock.Mock(),
                                    load_model=lambda: lambda texts: []):
            server = threading.Thread(target=semantic.serve, args=(self.kb,), daemon=True)
            server.start()
            server.join(5)
            self.assertFalse(server.is_alive())

    def test_search_finds_a_note_by_its_aliases_and_summary(self) -> None:
        (self.kb / "Finance" / "Sortino ratio.md").write_text(
            "---\naliases: [downside deviation ratio, rapporto di Sortino]\nsummary: Return over the volatility of losses only.\n"
            "tags: [risk]\n---\nDefinizione con la formula.")
        (self.kb / "Finance" / "Kelly.md").write_text("---\naliases:\n  - criterio di Kelly\n  - 'bet sizing'\n---\nf* = p - q/b")
        self.assertEqual(kb.frontmatter((self.kb / "Finance" / "Kelly.md").read_text()),
                         {"aliases": ["criterio di Kelly", "bet sizing"]})
        self.assertEqual(kb.summary(self.kb, "Finance/Sortino ratio.md"), "Return over the volatility of losses only.")
        self.assertEqual(kb.summary(self.kb, "Finance/Kelly.md"), "")
        self.assertEqual(kb.search(self.kb, "rapporto di sortino")[0]["path"], "Finance/Sortino ratio.md")
        self.assertEqual(kb.search(self.kb, "how much to bet: bet sizing")[0]["path"], "Finance/Kelly.md")

    def test_a_note_the_query_names_comes_first_whatever_its_similarity(self) -> None:
        (self.kb / "Finance" / "Drawdown.md").write_text(
            "---\naliases: [perdita massima, MDD, DD]\n---\nThe fall from a peak.")
        (self.kb / "Finance" / "Risk.md").write_text("A drawdown limit caps the risk. Size a trade by its drawdown.")
        similarities = {"Finance/Risk.md": 0.86, "Finance/Drawdown.md": 0.7, "Finance/Quant/Sharpe ratio.md": 0.7}
        for query in ("drawdown", "Perdita massima", "mdd", " dd? ", "cos'è il drawdown?", "spiegami la MDD",
                      "come si calcola il DD?"):
            self.assertEqual(self.named_notes(query, similarities)[0], "Finance/Drawdown.md", query)
        self.assertEqual(self.named_notes("which ratio suits a drawdown plan", similarities), ["Finance/Drawdown.md", "Finance/Risk.md"])

    def test_a_list_of_resources_ranks_below_the_notes_on_the_concept(self) -> None:
        resources = "Finance/0-resources.md"
        (self.kb / resources).write_text("| Resource | Use |\n|---|---|\n| QuantStats | Volatility and deep fall of a strategy |\n| Riskfolio | Volatility of a strategy |")
        (self.kb / "Finance" / "Drawdown.md").write_text("The fall of a strategy from a peak, against its volatility.")
        similarities = {resources: 0.9, "Finance/Drawdown.md": 0.86, "Finance/Quant/Sharpe ratio.md": 0.7}
        message = "how deep does a strategy with this volatility fall"
        self.assertEqual(self.named_notes(message, similarities), ["Finance/Drawdown.md", resources])
        self.assertEqual(self.named_notes("resources", similarities)[0], resources)

    def named_notes(self, message: str, similarities: dict[str, float] | None = None) -> list[str]:
        """The notes a search for `message` finds: with `similarities`, as when the embedding server answers with them. The
        model's vocabulary holds the everyday words the tests use."""
        import semantic  # noqa: PLC0415

        semantic.is_everyday_word.cache_clear()
        self.addCleanup(semantic.is_everyday_word.cache_clear)
        tokenizer = self.root.parent / "cache" / "models" / f"models--test--{semantic.MODEL.rpartition('/')[2]}-onnx" / "snapshots" / "1" / "tokenizer.json"
        tokenizer.parent.mkdir(parents=True, exist_ok=True)
        everyday_words = ("main", "set", "test", "titolo", "Region", "C", "O", "R", "MA")
        tokenizer.write_text(json.dumps({"model": {"vocab": [[f"▁{word}", -9.5] for word in everyday_words]}}, ensure_ascii=False))

        answer = None if similarities is None else sorted(
            ({"path": note, "similarity": similarity} for note, similarity in similarities.items()), key=lambda match: -match["similarity"])
        with mock.patch.multiple(semantic, CACHE=self.root.parent / "cache", query=mock.Mock(return_value=answer)):
            return [match["path"] for match in kb.search(self.kb, message)]

    def test_a_longer_message_brings_each_note_it_names(self) -> None:
        for note, text in {"Drawdown.md": "The fall from a peak.", "Components.md": "---\naliases: [PCA]\n---\nAxes of the most variance.",
                           "R.md": "A language for statistics.", "Errors.md": "---\naliases: [mean absolute error, MA]\n---\nThe average miss."}.items():
            (self.kb / "Finance" / note).write_text(text)
        similarities = {f"Other/{number}.md": 0.8 for number in range(40)}
        cases = {"calcola il drawdown della strategia e salva il risultato": "Finance/Drawdown.md",
                 "aggiungi la PCA al notebook": "Finance/Components.md",
                 "riscrivi in R lo script che disegna il grafico": "Finance/R.md",
                 "disegna la MA dei prezzi nel grafico": "Finance/Errors.md"}
        for message, note in cases.items():
            self.assertEqual(self.named_notes(message), [note], message)
            self.assertEqual(self.named_notes(message, {**similarities, note: 0.82}), [note], message)
        # A technical word names its note when that is in the closest tenth of the KB.
        message = "aggiungi il drawdown al notebook che stiamo scrivendo"
        farther_notes = {f"Far/{number}.md": 0.7 for number in range(500)}
        self.assertEqual(self.named_notes(message, {**similarities, **farther_notes, "Finance/Drawdown.md": 0.79}), ["Finance/Drawdown.md"])
        # A name of several words does so however far the note is.
        message = "rifai il test, non mi convince come usi il mean absolute error"
        self.assertEqual(self.named_notes(message, {**similarities, "Finance/Errors.md": 0.7}), ["Finance/Errors.md"])
        found_notes = self.named_notes("calcola il drawdown e aggiungi la PCA al notebook del progetto",
                                       {**similarities, "Finance/Drawdown.md": 0.82, "Finance/Components.md": 0.82})
        self.assertCountEqual(found_notes, ["Finance/Components.md", "Finance/Drawdown.md"])

    def test_an_everyday_word_in_a_longer_message_brings_no_note(self) -> None:
        for note in ("main", "C", "O", "t-test"):
            (self.kb / "Finance" / f"{note}.md").write_text("Text.")
        similarities = {**{f"Other/{number}.md": 0.8 for number in range(40)}, "Finance/main.md": 0.79, "Finance/C.md": 0.82, "Finance/O.md": 0.82,
                        "Finance/t-test.md": 0.82}
        self.assertEqual(self.named_notes("sposta i cambiamenti di questa sessione su main", similarities), [])
        self.assertEqual(self.named_notes("C'è un errore nel grafico della pagina", similarities), [])
        self.assertEqual(self.named_notes("O preferisci cambiare il grafico della pagina", similarities), [])
        self.assertEqual(self.named_notes("lancia ogni test della pagina e correggi gli errori", similarities), [])

    def test_an_everyday_word_brings_no_note_even_when_the_note_is_among_the_closest(self) -> None:
        for note in ("set", "test", "Titolo", "region"):
            (self.kb / "Finance" / f"{note}.md").write_text("Text.")
        similarities = {f"Finance/{note}.md": 0.82 for note in ("set", "test", "Titolo", "region")}
        for message in ("metti il set di icone nuovo", "lancia i test e dimmi se passano", "cambia il titolo della pagina",
                        "move the server to another region"):
            self.assertEqual(self.named_notes(message, similarities), [], message)

    def test_a_name_with_symbols_needs_them_in_the_message(self) -> None:
        (self.kb / "Finance" / "Properties.md").write_text("---\naliases: [--variabile]\n---\nText.")
        similarities = {**{f"Other/{number}.md": 0.8 for number in range(40)}, "Finance/Properties.md": 0.81}
        self.assertEqual(self.named_notes("rinomina la variabile in user_id e lancia i test", similarities), [])
        self.assertEqual(self.named_notes("scrivi --variabile nel foglio di stile della pagina", similarities), ["Finance/Properties.md"])

    def test_a_technical_word_said_in_passing_brings_no_note(self) -> None:
        (self.kb / "Finance" / "Breakout.md").write_text("---\naliases: [ORB]\n---\nThe range of the first minutes.")
        similarities = {**{f"Other/{number}.md": 0.8 for number in range(40)}, "Finance/Breakout.md": 0.79}
        self.assertEqual(self.named_notes("anima la orb di vetro nella pagina iniziale", similarities), [])

    def test_a_question_finds_a_note_whose_name_is_one_letter(self) -> None:
        (self.kb / "Finance" / "R.md").write_text("A language for statistics.")
        for question in ("cos'è R?", "what is R?", "R", "what is R's syntax?"):
            self.assertEqual(self.named_notes(question), ["Finance/R.md"], question)
            self.assertEqual(self.named_notes(question, {"Finance/R.md": 0.7, "Finance/Quant/Sharpe ratio.md": 0.8}), ["Finance/R.md"], question)

    def test_the_aliases_of_a_list_without_indentation_count(self) -> None:
        text = "---\naliases:\n- criterio di Kelly\n- bet sizing\ntags:\n- risk\n---\nf* = p - q/b"
        self.assertEqual(kb.frontmatter(text), {"aliases": ["criterio di Kelly", "bet sizing"]})
        self.assertEqual(kb.with_fields(text, "", ["Kelly"]),
                         '---\naliases:\n  - "criterio di Kelly"\n  - "bet sizing"\n  - "Kelly"\ntags:\n- risk\n---\nf* = p - q/b')
        (self.kb / "Finance" / "Sizing.md").write_text(text)
        self.assertEqual(self.named_notes("criterio di kelly"), ["Finance/Sizing.md"])

    def test_a_search_by_words_puts_the_note_with_that_alias_first(self) -> None:
        (self.kb / "Finance" / "Standard deviation.md").write_text("---\naliases: [sigma, SD]\n---\nThe spread of returns.")
        (self.kb / "Finance" / "Sigma algebra.md").write_text("A sigma algebra holds the events. Sigma, sigma, sigma.")
        for query in ("sigma", "SD", "spiegami sigma"):
            found_notes = kb.search(self.kb, query, by_meaning=False)
            self.assertEqual(found_notes[0]["path"], "Finance/Standard deviation.md", query)
        self.assertEqual(kb.search(self.kb, "spread", by_meaning=False), [])

    def test_summary_and_aliases_go_into_the_frontmatter_and_keep_the_rest(self) -> None:
        text = "---\ntags: [risk]\naliases:\n  - Sortino\nsummary: old\ncreated: 2026-01-01\n---\n# Sortino\nBody."
        updated = kb.with_fields(text, 'Rapporto "downside" di rendimento.', ["sortino", "downside ratio"])
        self.assertEqual(kb.frontmatter(updated), {"summary": 'Rapporto "downside" di rendimento.',
                                                      "aliases": ["Sortino", "downside ratio"]})
        self.assertIn("tags: [risk]\ncreated: 2026-01-01\n---\n# Sortino\nBody.", updated)
        self.assertEqual(kb.with_fields("Body.", "Sums it up.", []), '---\nsummary: "Sums it up."\n---\nBody.')
        self.assertEqual(kb.with_fields("Body.", "", []), "Body.")
        ruled = "---\n\n- a rule\n\n---\nMore."
        self.assertEqual(kb.with_fields(ruled, "Rules.", []), '---\nsummary: "Rules."\n---\n' + ruled)

    def test_eval_measures_the_search_on_a_test_set(self) -> None:
        cases = [{"query": "sharpe ratio", "expected": ["Finance/Quant/Sharpe ratio.md"], "kind": "title"},
                 {"query": "reward per unit of risk", "expected": ["Finance/Quant/Sharpe ratio.md"], "kind": "paraphrase"},
                 {"query": "fix the failing test", "expected": [], "kind": "negative"}]
        report = kb.evaluate(self.kb, cases)
        self.assertEqual((report["n_of_cases"], report["recall"]), (3, 0.667))
        self.assertEqual(report["recall_by_kind"], {"negative": 1.0, "paraphrase": 0.0, "title": 1.0})
        self.assertEqual([miss["query"] for miss in report["misses"]], ["reward per unit of risk"])

    def test_eval_follows_the_notes_into_the_agents_tree(self) -> None:
        agent_file, own_file = self.kb / "agent.json", self.kb / "own.json"
        own_cases, agent_cases = ([{"query": "sharpe ratio", "expected": [note]}] for note in (
            "Finance/Quant/Sharpe ratio.md", "Finance/Ratios/Sharpe ratio.md"))
        own_file.write_text(json.dumps(own_cases))
        self.assertEqual(kb.test_set([own_file, agent_file], self.kb), own_cases)
        agent_file.write_text(json.dumps(agent_cases))
        self.assertEqual(kb.test_set([own_file, agent_file], self.kb), own_cases)
        (self.kb / "Finance/Quant").rename(self.kb / "Finance/Ratios")
        self.assertEqual(kb.test_set([own_file, agent_file], self.kb), agent_cases)

    def test_a_proposed_note_goes_into_the_kb_folder_its_term_names(self) -> None:
        kb.connect(str(self.kb))
        terms = {"terms": [{"name": "Kelly", "folder": "Notes/Finance/Quant"}, {"name": "Beta", "folder": "Quant"},
                           {"name": "Kappa", "folder": "Finance/Quant/Finance/Quant"},
                           {"name": "Greeks", "folder": "Finance/Options"}]}
        kelly, beta, kappa, greeks = self.post("/api/kb/terms", terms)[1]["terms"]
        self.assertEqual([kelly["path"], beta["path"], kappa["path"], greeks["path"]],
                         ["Finance/Quant/Kelly.md", "Finance/Quant/Beta.md", "Finance/Quant/Kappa.md",
                          "Finance/Options/Greeks.md"])

    def test_lint_finds_links_to_missing_notes_and_stubs(self) -> None:
        kb.connect(str(self.kb))
        (self.kb / "Finance" / "Volatility.md").write_text(
            "Standard deviation of returns, annualised with the square root of time. See [[Sharpe ratio]], "
            "[[Sortino ratio|Sortino]], [[sortino ratio]], [[GARCH#fit]] and ![[chart.png]]. Also [[Quant/Sharpe ratio]], "
            "[[./Quant/sharpe ratio]], [[../Finance/Quant/Sharpe ratio]] and `[[Code]]`. " * 2)
        self.assertEqual(kb.lint(self.kb)["n_of_notes"], 2)
        report = kb.lint(self.kb, "Finance")
        self.assertEqual(report["unresolved"], {"GARCH": ["Finance/Volatility.md"],
                                                "Sortino ratio": ["Finance/Volatility.md"]})
        self.assertEqual(report["stubs"], ["Finance/Quant/Sharpe ratio.md"])
        # The Sharpe ratio note names volatility in its text: the place for a link to the orphan.
        self.assertEqual(report["orphans"], {"Finance/Volatility.md": ["Finance/Quant/Sharpe ratio.md"]})
        self.assertEqual(report["without_summary"], ["Finance/Quant/Sharpe ratio.md", "Finance/Volatility.md"])
        (self.kb / "Finance" / "Risk.md").write_text("---\nsummary: Risk.\n---\nVolatility is one measure of risk. "
                                                        "See [[Volatility]].")
        (self.kb / "Finance" / "Options.md").write_text("---\naliases: [Greeks]\n---\nPriced with implied volatility.")
        (self.kb / "Finance" / "Hedging.md").write_text("Delta from the greeks. `Options` in code is no mention.")
        report = kb.lint(self.kb, "Finance")
        # Hedging names Options by its alias; Risk links Volatility; nothing names Risk or Hedging.
        self.assertEqual(report["orphans"], {"Finance/Options.md": ["Finance/Hedging.md"]})
        (self.kb / "Finance" / "Volatility copy").mkdir()
        (self.kb / "Finance" / "Volatility copy" / "Volatility.md").write_text("Same name.")
        (self.kb / "Finance" / "0-TODO.md").write_text("Read Hull.")
        (self.kb / "Finance" / "Quant" / "0-TODO.md").write_text("Read Kelly.")
        # Only the name a link uses alone is ambiguous; 0-TODO in every folder is a convention that stays unlinked.
        self.assertEqual(kb.lint(self.kb)["duplicate_names"],
                         {"Volatility": ["Finance/Volatility copy/Volatility.md", "Finance/Volatility.md"]})
        (self.kb / "Finance" / "Bonds.md").write_text("---\naliases: [Greeks, Fixed income]\n---\nYield.")
        names_report = kb.lint(self.kb)
        # Two notes claim the alias Greeks, so a text that says greeks points at both.
        self.assertEqual(names_report["shared_aliases"], {"Greeks": ["Finance/Bonds.md", "Finance/Options.md"]})
        # The unlinked copy shares its file name with the linked note: "volatility" in a text names neither.
        self.assertNotIn("Finance/Volatility copy/Volatility.md", names_report["orphans"])
        shutil.rmtree(self.kb / "Finance" / "Volatility copy")
        (self.kb / "Finance" / "Bonds.md").unlink()
        kb.save_excluded(self.kb, ["Finance/Quant"], kb.LINT_SKIPPED)
        (self.kb / "Finance" / "Risk.md").write_text("---\nsummary: Risk.\n---\nMeasured on returns.")
        report = kb.lint(self.kb)
        self.assertNotIn("Finance/Quant/Sharpe ratio.md", report["stubs"] + report["without_summary"])
        # Volatility is an orphan again, and the archived Sharpe ratio note that names it is no place for its link.
        self.assertEqual(report["orphans"]["Finance/Volatility.md"], ["Finance/Options.md"])
        self.assertEqual(kb.snapshot()["lint_skipped"], ["Finance/Quant"])
        with self.assertRaises(kb.Invalid):
            kb.lint(self.kb, "Finance/Quant")
        self.assertIn("Finance/Quant/Sharpe ratio.md", kb.notes(self.kb))

    def test_lint_reads_an_aliased_link_inside_a_table(self) -> None:
        self.add_notes("Finance/Volatility.md")
        (self.kb / "Finance" / "Ratios.md").write_text(
            "| Ratio | Uses |\n| --- | --- |\n| [[Sharpe ratio\\|Sharpe]] | [[Volatility#Yearly\\|volatility]] |\n"
            "| [[Omega ratio\\|Omega]] | losses |\n")
        report = kb.lint(self.kb)
        self.assertEqual(report["unresolved"], {"Omega ratio": ["Finance/Ratios.md"]})
        self.assertEqual(report["orphans"], {})

    def test_the_agent_reads_and_excludes_folders_from_the_command_line(self) -> None:
        kb.connect(str(self.kb))
        (self.kb / "Journal").mkdir()
        (self.kb / "Journal" / "Monday.md").write_text("Dear diary.")
        env = {**os.environ, "KULMINE_CONFIG_HOME": str(kb.CONFIG.parent)}

        def run(*args: str) -> str:
            return subprocess.run([sys.executable, "-I", str(HERE / "kb.py"), *args], env=env, capture_output=True,
                                  text=True, check=True).stdout

        notes = run("notes", "Finance")
        self.assertEqual(notes.strip(), str(self.kb / "Finance" / "Quant" / "Sharpe ratio.md"))
        self.assertEqual(json.loads(run("exclude", "journal/"))["excluded"], ["Journal"])
        self.assertEqual(run("notes").strip(), str(self.kb / "Finance" / "Quant" / "Sharpe ratio.md"))
        self.assertEqual(run("notes", "JOURNAL"), "")
        self.assertEqual(json.loads(run("include", "journal"))["n_of_notes"], 2)


class Servers(unittest.TestCase):
    """The background servers of `kulmine open`, started as a person starts them."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.environment = {name: value for name, value in os.environ.items() if name not in webapp.switches.KEYS_BY_VARIABLE}
        self.environment["KULMINE_APP_HOME"] = str(Path(folder.name) / "state")
        self.addCleanup(self.stop_server)

    def stop_server(self) -> None:
        """Stop the server and wait for the end of its process, which writes in the folder until then."""
        server = self.ping()
        if server:
            webapp.stop(server)
            with contextlib.suppress(ProcessLookupError):
                for _ in range(100):
                    os.kill(server["pid"], 0)
                    time.sleep(0.05)

    def ping(self) -> dict | None:
        with mock.patch.object(webapp, "SERVERS", Path(self.environment["KULMINE_APP_HOME"]) / "servers"):
            return webapp.running(self.root)

    def open(self, script: Path = HERE / "webapp.py", **switches: str) -> dict:
        """The server `kulmine open` finds or starts."""
        opened = subprocess.run([sys.executable, str(script), "open", "--no-open", "--root", str(self.root)],
                                env={**self.environment, **switches}, capture_output=True, text=True, check=True).stdout
        server = self.ping()
        self.assertTrue(server, opened)
        self.assertIn(server["url"], opened)
        return server

    def test_a_script_can_open_the_browser(self) -> None:
        address_file = self.root / "address"
        browser = self.root / "browser.py"
        browser.write_text(f"import sys\nopen({str(address_file)!r}, 'w').write(sys.argv[1])\n")
        subprocess.run([sys.executable, str(HERE / "webapp.py"), "open", "--open", "--root", str(self.root)], check=True,
                       env={**self.environment, "BROWSER": f"{sys.executable} {browser} %s"}, capture_output=True)
        self.assertEqual(address_file.read_text(), self.ping()["url"])

    def test_the_same_app_serves_every_open(self) -> None:
        self.assertEqual(self.open()["pid"], self.open()["pid"])

    def test_an_app_with_other_switches_gives_its_address_to_a_new_one(self) -> None:
        first = self.open()
        second = self.open(KULMINE_STYLE="off")
        self.assertNotEqual(first["pid"], second["pid"])
        self.assertEqual(first["url"], second["url"])

    def test_an_app_with_older_code_gives_its_address_to_a_new_one(self) -> None:
        copy = Path(self.environment["KULMINE_APP_HOME"]).parent / "older"
        for folder in ("app", "hooks", "skills"):
            shutil.copytree(HERE.parent / folder, copy / folder, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        # An app from before `/api/stop` answers its ping without a version.
        code = (copy / "app" / "webapp.py").read_text(encoding="utf-8")
        for sentence in (', "version": VERSION', '''        if self.path == "/api/stop":
            return self.stop()
'''):
            self.assertIn(sentence, code)
            code = code.replace(sentence, "")
        (copy / "app" / "webapp.py").write_text(code, encoding="utf-8")
        first = self.open(copy / "app" / "webapp.py")
        second = self.open()
        self.assertNotEqual(first["pid"], second["pid"])
        self.assertEqual(first["url"], second["url"])


if __name__ == "__main__":
    unittest.main()
