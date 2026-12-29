"""The routes of the knowledge base (KB) screen, its backup and its upkeep. Run with `python3 -m unittest`."""

from __future__ import annotations

import datetime
import json
import sys
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kb  # noqa: E402
import kb_api  # noqa: E402
import kb_backup  # noqa: E402
import latex_snippets  # noqa: E402
import note_text  # noqa: E402
import page_data  # noqa: E402
from kb_compare import AI, MINE  # noqa: E402
from test_ai_copy import run_git  # noqa: E402
from test_kb_sides import KELLY, SHARPE, TwoSides  # noqa: E402

SHOUT = "<!doctype html><title>Shout</title><script>document.title = 'Loud'</script>"


class Routes(TwoSides):
    def setUp(self) -> None:
        super().setUp()
        kb_api._sides_by_kb.clear()

    def state(self) -> dict:
        return json.loads(self.get("/api/kb/state")[1])

    def change(self, operation: str, **parameters: object) -> tuple[int, dict]:
        return self.post("/api/kb/change", {"operation": operation, **parameters})

    def response(self, path: str) -> urllib.request.addinfourl:
        return urllib.request.urlopen(self.url + path)

    def test_the_state_comes_again_only_after_a_change(self) -> None:
        state = self.state()
        self.assertEqual((state["name"], state["has_ids"], state["backup"]["minutes"]), ("Notes", True, 0))
        self.assertEqual(self.get(f"/api/kb/state?version={state['version']}"), (204, ""))
        status, edit_reply = self.change("edit", key=self.key(SHARPE), side=MINE, part="body", text="Return per risk",
                                    base="Return over volatility.")
        self.assertEqual((status, edit_reply["saved"]), (200, "Return per risk"))
        self.assertNotEqual(self.state()["version"], state["version"])
        self.assertEqual(self.state()["undo"], "Edited Sharpe ratio")
        self.assertEqual(self.change("undo")[0], 200)
        self.assertEqual(self.body(self.kb, SHARPE), "Return over volatility.")

    def test_a_refused_change_says_why(self) -> None:
        for operation, parameters, status in [
                ("undo", {}, 400), ("burn", {}, 400), ("delete", {"key": "gone", "side": MINE}, 409),
                ("create", {"side": "theirs", "folder": ""}, 400), ("create", {"side": MINE, "folder": "../.."}, 400)]:
            answer_status, refusal = self.change(operation, **parameters)
            self.assertEqual(answer_status, status, operation)
            self.assertTrue(refusal["error"])

    def test_a_note_opens_with_both_versions_and_its_links(self) -> None:
        note = json.loads(self.get(f"/api/kb/note?key={self.key(SHARPE)}")[1])
        self.assertEqual((note[MINE]["body"], note[AI]["body"]), ("Return over volatility.",) * 2)
        self.assertEqual(note[MINE]["linking_keys"], [self.key("Finance/Volatility.md")])
        self.assertEqual(self.get("/api/kb/note?key=gone")[0], 409)

    def test_a_byte_that_is_no_character_still_opens(self) -> None:
        (self.kb / "Finance/Old.md").write_bytes(b"Caff\xe8 e rischio")
        key = self.key("Finance/Old.md")
        self.assertEqual(json.loads(self.get(f"/api/kb/note?key={urllib.parse.quote(key)}")[1])[MINE]["body"], "Caff? e rischio")

    def test_an_html_file_from_the_web_runs_apart_from_the_app(self) -> None:
        (self.kb / "Finance/Shout.html").write_text(SHOUT)
        with self.response("/api/kb/file?note=Finance/Volatility.md&target=Shout.html") as response:
            self.assertEqual(response.headers["Content-Security-Policy"], "sandbox allow-scripts allow-popups")
            self.assertTrue(response.read().decode().startswith(SHOUT))
        self.assertEqual(self.get("/api/kb/file?note=Finance/Volatility.md&target=../../shop/.git/config")[0], 204)

    def test_an_html_note_loads_the_files_beside_it_on_both_sides(self) -> None:
        for side, folder in ((MINE, self.kb), (AI, self.agent_kb)):
            (folder / "Finance/img").mkdir()
            (folder / "Finance/Più idee.html").write_text('<link rel="stylesheet" href="style.css"><img src="img/chart.png">')
            (folder / "Finance/style.css").write_text(f"/* {side} */")
            (folder / "Finance/img/chart.png").write_bytes(b"\x89PNG " + side.encode())
        self.commit_agent()
        for side in (MINE, AI):
            key = urllib.parse.quote(self.key("Finance/Più idee.html", side))
            with self.response(f"/api/kb/file?side={side}&key={key}") as response:
                address = response.url
                self.assertEqual(address, f"{self.url}/kb/files/{side}/Finance/Pi%C3%B9%20idee.html")
                self.assertEqual(response.headers["Content-Security-Policy"], "sandbox allow-scripts allow-popups")
            for asset, media_type, content in [("style.css", "text/css", f"/* {side} */".encode()),
                                               ("img/chart.png", "image/png", b"\x89PNG " + side.encode())]:
                with urllib.request.urlopen(urllib.parse.urljoin(address, asset)) as response:
                    self.assertEqual((response.headers["Content-Type"], response.read()), (media_type, content))
                    self.assertIsNone(response.headers["Access-Control-Allow-Origin"])

    def test_the_address_of_a_file_reaches_only_the_files_a_note_needs(self) -> None:
        outside = self.kb.parent / "outside.css"
        outside.write_text("secret")
        (self.kb / "Finance/linked.css").symlink_to(outside)
        (self.kb / "Finance/keys.txt").write_text("secret")
        (self.kb / ".obsidian").mkdir(exist_ok=True)
        (self.kb / ".obsidian/theme.css").write_text("secret")
        for refused in ("mine/../outside.css", "mine/%2E%2E/outside.css", "mine/Finance/..%2F..%2Foutside.css",
                        f"mine/{urllib.parse.quote(str(outside))}", "mine/Finance/linked.css", "mine/Finance/keys.txt",
                        "mine/.obsidian/theme.css", "mine/Finance", "mine/gone.css", "mine/", "theirs/Finance/keys.txt", ""):
            self.assertEqual(self.get(f"/kb/files/{refused}")[0], 404, refused)

    def test_the_address_of_a_markdown_note_opens_it_on_the_screen(self) -> None:
        with self.response(f"/kb/files/ai/{urllib.parse.quote(SHARPE)}") as response:
            self.assertEqual(response.url, f"{self.url}/kb#{self.key(SHARPE)}")

    def test_a_page_kept_in_the_kb_opens_at_its_old_address_with_its_comments(self) -> None:
        self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "comments", "operation": "set",
                                     "id": "c1", "doc": {"text": "Why now?"}})
        [project] = json.loads(self.get("/api/kb/pages")[1])["projects"]
        self.assertEqual([page["address"] for page in project["pages"]], ["plan/checkout.html"])
        note_id = self.change("keep_page", address="plan/checkout.html", folder="Finance")[1]["note"]
        with self.response("/pages/plan/checkout.html") as response:
            self.assertEqual(response.url, f"{self.url}/pages/@kb/{note_id}.html")
            self.assertIn("/page_tools.js", response.read().decode())
        with self.response(f"/api/kb/file?side=mine&key={note_id}") as response:
            self.assertEqual(response.url, f"{self.url}/pages/@kb/{note_id}.html")
        comments = json.loads(self.get(f"/api/page-data?page=@kb/{note_id}.html")[1])["collections"]["comments"]
        self.assertEqual(comments["c1"]["text"], "Why now?")
        self.assertEqual(json.loads(self.get("/api/kb/pages")[1])["projects"], [])

    def test_a_page_git_ignores_moves_into_the_kb_from_another_project(self) -> None:
        page = self.root.parent / "blog/.kulmine/local/report/costs.html"
        page.parent.mkdir(parents=True)
        page.write_text("<!doctype html><title>What fees cost</title>")
        page_data.write(page, "comments", "c1", "set", {"text": "Which fees?"})
        projects = json.loads(self.get("/api/kb/pages")[1])["projects"]
        [address] = [page["address"] for project in projects if project["name"] == "blog" for page in project["pages"]]
        self.assertRegex(address, r"^@[0-9a-f]{8}/@local/report/costs\.html$")
        self.assertIn("What fees cost", self.get(f"/pages/{address}")[1])
        note_id = self.change("keep_page", address=address, folder="Finance")[1]["note"]
        self.assertFalse(page.exists())
        comments = json.loads(self.get(f"/api/page-data?page=@kb/{note_id}.html")[1])["collections"]["comments"]
        self.assertEqual(comments["c1"]["text"], "Which fees?")

    def test_a_note_saved_from_a_page_has_its_id_at_once(self) -> None:
        saved_note = self.post("/api/kb/note", {"path": "Finance/Edge.md", "content": "An advantage.", "base": None})[1]
        self.assertTrue(note_text.OWN_ID.fullmatch(note_text.id_of("Edge.md", saved_note["content"])))
        self.assertEqual(self.body(self.kb, "Finance/Edge.md"), "An advantage.")

    def test_the_snippets_of_obsidian_become_the_users_own_file(self) -> None:
        plugin_file = self.kb / latex_snippets.PLUGIN_FILE
        self.assertEqual(json.loads(self.get("/api/kb/snippets")[1])["origin"], "default")
        plugin_file.parent.mkdir(parents=True)
        plugin_file.write_text(json.dumps({"snippets": 'export default [{trigger: "PP"}]',
                                           "snippetVariables": 'export default {"${GREEK}": "alpha"}'}))
        snippets = json.loads(self.get("/api/kb/snippets")[1])
        self.assertEqual(snippets["origin"], "obsidian")
        self.assertIn('export const variables = {"${GREEK}": "alpha"}', snippets["source"])
        self.post("/api/kb/snippets", {"source": "export default []"})
        self.assertEqual(json.loads(self.get("/api/kb/snippets")[1]), {"source": "export default []", "origin": "kulmine"})


class Backup(TwoSides):
    def setUp(self) -> None:
        super().setUp()
        self.github = self.kb.parent / "github.git"
        run_git(self.kb.parent, "init", "-q", "--bare", "-b", "main", str(self.github))
        run_git(self.kb, "remote", "add", "origin", str(self.github))
        run_git(self.kb, "push", "-q", "-u", "origin", "main")
        self.laptop = self.kb.parent / "laptop"
        run_git(self.kb.parent, "clone", "-q", str(self.github), str(self.laptop))
        self.upkeep = kb_backup.Upkeep(lambda: self.sides)

    def on_laptop(self, path: str, text: str) -> None:
        (self.laptop / path).write_text(text)
        run_git(self.laptop, "commit", "-q", "-am", "From the laptop")
        run_git(self.laptop, "push", "-q")

    def with_obsidian_git(self, **plugin_settings: object) -> None:
        plugin_folder = self.kb / ".obsidian/plugins/obsidian-git"
        plugin_folder.mkdir(parents=True)
        (self.kb / ".obsidian/community-plugins.json").write_text('["obsidian-git"]')
        (plugin_folder / "data.json").write_text(json.dumps(plugin_settings))

    def test_a_backup_commits_merges_and_pushes(self) -> None:
        self.on_laptop(KELLY, "Written on the laptop.")
        (self.kb / SHARPE).write_text("Written here.")
        self.assertEqual(kb_backup.back_up_and_record(self.kb)["error"], "")
        self.assertEqual((self.kb / KELLY).read_text(), "Written on the laptop.")
        run_git(self.laptop, "pull", "-q")
        self.assertEqual((self.laptop / SHARPE).read_text(), "Written here.")
        self.assertRegex(run_git(self.kb, "log", "--format=%s", "-3"), r"KB backup: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d")

    def test_the_first_backup_of_a_branch_sends_it_to_github(self) -> None:
        run_git(self.kb, "branch", "--unset-upstream")
        run_git(self.kb, "update-ref", "-d", "refs/remotes/origin/main")
        run_git(self.github, "update-ref", "-d", "refs/heads/main")
        (self.kb / SHARPE).write_text("Written here.")
        self.assertEqual(kb_backup.back_up_and_record(self.kb)["error"], "")
        self.assertEqual(run_git(self.github, "rev-parse", "main"), run_git(self.kb, "rev-parse", "main"))
        run_git(self.kb, "remote", "remove", "origin")
        (self.kb / SHARPE).write_text("Written again.")
        self.assertEqual(kb_backup.back_up_and_record(self.kb)["error"], "")
        self.assertFalse(kb_backup.backup_state(self.kb)["has_remote"])

    def test_two_edits_of_the_same_line_wait_for_the_user(self) -> None:
        self.on_laptop(SHARPE, "Written on the laptop.")
        (self.kb / SHARPE).write_text("Written here.")
        self.assertIn(SHARPE, kb_backup.back_up_and_record(self.kb)["error"])
        self.assertEqual((self.kb / SHARPE).read_text(), "Written here.")
        self.assertEqual(run_git(self.kb, "status", "--porcelain"), "")

    def test_the_backup_starts_with_the_settings_of_obsidian_git(self) -> None:
        self.assertEqual(kb_backup.minutes_between_backups(self.kb), 0)
        self.with_obsidian_git(autoSaveInterval=10, autoCommitMessage="vault backup: {{date}} ({{numFiles}})",
                               commitDateFormat="DD/MM/YYYY")
        self.assertEqual(kb_backup.minutes_between_backups(self.kb), 10)
        self.assertEqual(kb_backup.commit_message(self.kb, 3, datetime.datetime(2026, 12, 25)),
                         "vault backup: 25/12/2026 (3)")
        self.post("/api/kb/backup", {"minutes": 0})
        self.assertEqual(kb_backup.minutes_between_backups(self.kb), 0)
        self.assertEqual(kb.connected(), self.kb)

    def test_a_tick_backs_up_once_the_interval_has_passed(self) -> None:
        kb_backup.choose_minutes(10)
        (self.kb / SHARPE).write_text("Written here.")
        now = time.time()
        self.upkeep.tick(now)
        self.assertEqual(run_git(self.kb, "status", "--porcelain"), "")
        (self.kb / SHARPE).write_text("Written again.")
        self.upkeep.tick(now + 60)
        self.assertNotEqual(run_git(self.kb, "status", "--porcelain"), "")
        self.upkeep.tick(now + 700)
        self.assertEqual(run_git(self.kb, "status", "--porcelain"), "")

    def test_the_users_notes_reach_the_agent_once_they_rest(self) -> None:
        new_note = self.kb / "Finance/Edge.md"
        new_note.write_text("An advantage.")
        now = time.time()
        self.upkeep.tick(now)
        self.assertFalse((self.agent_kb / "Finance/Edge.md").exists())
        self.assertEqual(note_text.id_of("Edge.md", new_note.read_text()), "")
        page_data.os.utime(new_note, (now - 120, now - 120))
        self.upkeep.tick(now + 1)
        self.upkeep.tick(now + 62)
        self.assertNotEqual(note_text.id_of("Edge.md", new_note.read_text()), "")
        self.assertEqual((self.agent_kb / "Finance/Edge.md").read_text(), new_note.read_text())
        self.assertEqual(self.differences(), {})


if __name__ == "__main__":
    unittest.main()
