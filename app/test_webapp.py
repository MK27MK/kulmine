"""What kulmine's web app serves: its screens, the project's pages and the Obsidian vault. Run with
`python3 -m unittest`."""

from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import webapp  # noqa: E402
import vault  # noqa: E402


class WebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name).resolve()
        self.root = base / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".kulmine" / "pages" / "plan").mkdir(parents=True)
        (self.root / ".kulmine" / "pages" / "plan" / "checkout.html").write_text(
            '<!doctype html><title>Ship the new checkout</title>'
            '<meta name="kulmine:artifact" content="https://claude.ai/artifact/abc">')
        self.vault = base / "Notes"
        (self.vault / "Finance" / "Quant").mkdir(parents=True)
        (self.vault / "Finance" / "Quant" / "Sharpe ratio.md").write_text("Return over volatility.")
        (self.vault / ".obsidian").mkdir()
        vault.CONFIG = base / "config" / "config.json"
        vault.OBSIDIAN_CONFIGS = [base / "obsidian" / "obsidian.json"]
        vault.OBSIDIAN_CONFIGS[0].parent.mkdir()
        vault.OBSIDIAN_CONFIGS[0].write_text(json.dumps({"vaults": {
            "a1": {"path": str(base / "Gone"), "ts": 3}, "b2": {"path": str(self.vault), "ts": 2, "open": True}}}))
        webapp.Handler.project = webapp.glossary.Project(self.root)
        webapp.Handler.store = webapp.approvals.Store(self.root)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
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

    def test_every_screen_is_served_with_the_navigation(self) -> None:
        for screen, title in [("/", "kulmine"), ("/review", "Context review"), ("/glossary", "Glossary"),
                              ("/vault", "Obsidian vault")]:
            status, page = self.get(screen)
            self.assertEqual(status, 200, screen)
            self.assertIn(f"<title>{title}</title>", page)
            self.assertIn('<script src="/nav.js">', page)
        self.assertEqual(self.get("/favicon.ico")[0], 204)

    def test_the_home_page_lists_the_project_pages_and_serves_them(self) -> None:
        pages = json.loads(self.get("/api/pages")[1])["pages"]
        self.assertEqual([(p["path"], p["type"], p["title"], p["artifact"]) for p in pages],
                         [("plan/checkout.html", "plan", "Ship the new checkout", "https://claude.ai/artifact/abc")])
        self.assertIn("Ship the new checkout", self.get("/pages/plan/checkout.html")[1])
        self.assertEqual(self.get("/pages/../../.git/config")[0], 404)

    def test_a_connected_vault_keeps_roles_and_lists_their_notes(self) -> None:
        unconnected = json.loads(self.get("/api/vault")[1])
        self.assertIsNone(unconnected["vault"])
        self.assertEqual(unconnected["obsidian_vaults"], [str(self.vault)])
        status, snapshot = self.post("/api/vault/connect", {"path": str(self.vault)})
        self.assertEqual(status, 200)
        self.assertTrue((self.vault / ".kulmine" / "roles").is_dir())
        self.assertEqual(snapshot["folders"], ["Finance", "Finance/Quant"])
        status, snapshot = self.post("/api/vault/role", {"name": "Quant", "folders": ["Finance/Quant"]})
        self.assertEqual(status, 200)
        role = snapshot["roles"][0]
        self.assertEqual((role["slug"], role["folders"]), ("quant", ["Finance/Quant"]))
        self.assertEqual(role["notes"], [{"path": "Finance/Quant/Sharpe ratio.md",
                                          "url": "obsidian://open?vault=Notes&file=Finance%2FQuant%2FSharpe%20ratio"}])
        self.assertEqual(self.post("/api/vault/role", {"name": "Quant", "folders": ["../etc"]})[0], 400)
        self.assertEqual(self.post("/api/vault/role-delete", {"slug": "quant"})[1]["roles"], [])

    def test_a_term_links_to_its_note_or_proposes_one(self) -> None:
        self.assertIn("kulmine-terms", self.get("/terms.js")[1])
        terms = {"terms": [{"name": "Sharpe Ratio", "folder": "Finance"},
                           {"name": "Sortino ratio", "aliases": ["Sortino"], "folder": "Finance/Quant"},
                           {"name": "Drawdown", "folder": "../outside"}]}
        self.assertEqual(self.post("/api/vault/terms", terms), (200, {"vault": None, "terms": []}))
        vault.connect(str(self.vault))
        sharpe, sortino, drawdown = self.post("/api/vault/terms", terms)[1]["terms"]
        self.assertEqual((sharpe["exists"], sharpe["path"], sharpe["content"]),
                         (True, "Finance/Quant/Sharpe ratio.md", "Return over volatility."))
        self.assertEqual(sharpe["breadcrumb"], ["Notes", "Finance", "Quant", "Sharpe ratio"])
        self.assertEqual((sortino["exists"], sortino["path"], sortino["url"]), (False, "Finance/Quant/Sortino ratio.md", None))
        self.assertEqual(drawdown["path"], "Drawdown.md")

        status, saved = self.post("/api/vault/note", {"path": sortino["path"], "content": "Downside only.", "base": None})
        self.assertEqual((status, saved["exists"]), (200, True))
        self.assertEqual((self.vault / "Finance" / "Quant" / "Sortino ratio.md").read_text(), "Downside only.")
        self.assertEqual(self.post("/api/vault/note", {"path": sortino["path"], "content": "x", "base": None})[0], 409)
        status, _ = self.post("/api/vault/note", {"path": sharpe["path"], "content": "Excess return over volatility.",
                                                   "base": "Return over volatility."})
        self.assertEqual(status, 200)
        self.assertEqual((self.vault / sharpe["path"]).read_text(), "Excess return over volatility.")
        for path in ["../escape.md", ".obsidian/app.md", "Finance/notes.txt", ""]:
            self.assertEqual(self.post("/api/vault/note", {"path": path, "content": "x", "base": None})[0], 400, path)

    def test_the_agent_reads_a_role_notes_from_the_command_line(self) -> None:
        vault.connect(str(self.vault))
        vault.save_role(self.vault, "Quant", ["Finance"])
        env = {**os.environ, "KULMINE_CONFIG_HOME": str(vault.CONFIG.parent)}
        notes = subprocess.run([sys.executable, "-I", str(HERE / "vault.py"), "notes", "quant"], env=env,
                               capture_output=True, text=True, check=True).stdout
        self.assertEqual(notes.strip(), str(self.vault / "Finance" / "Quant" / "Sharpe ratio.md"))


if __name__ == "__main__":
    unittest.main()
