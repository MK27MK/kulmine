#!/usr/bin/env python3
"""What the review state says about a project's context, and how the Context screen changes it. Run with
`python3 -I -m unittest discover -p 'test_*.py'`.

The server test binds a port on 127.0.0.1, which Claude Code's sandbox blocks unless local binding is allowed.
"""

import http.server
import json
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
import approvals  # noqa: E402
import review  # noqa: E402

GUIDE = """---
title: Guide
---
Intro line.

# Shop

How the shop works.

## Opening hours

Nine to five.

```md
# not a heading
```

## Returns

Within thirty days.

### Receipts

Keep them.

## Returns

A second section with the same heading.
"""


# Holds every repository the tests make; Python deletes it when they end.
REPOSITORIES = tempfile.TemporaryDirectory()


def repository() -> Path:
    folder = tempfile.mkdtemp(dir=REPOSITORIES.name)
    subprocess.run(["git", "init", "-q", folder], check=True)
    return Path(folder).resolve()


class Sections(unittest.TestCase):
    def test_a_file_splits_at_each_heading_outside_code_blocks(self) -> None:
        found = approvals.sections(GUIDE)
        self.assertEqual([s.key for s in found], [approvals.TOP, "Shop", "Shop › Opening hours", "Shop › Returns",
                                                 "Shop › Returns › Receipts", "Shop › Returns (2)"])
        self.assertIn("# not a heading", found[2].text)
        self.assertTrue(found[0].text.startswith("---\ntitle: Guide"))
        self.assertEqual(found[3].line, 18)

    def test_trailing_spaces_and_blank_lines_are_no_change(self) -> None:
        self.assertEqual(approvals.normal("a  \n\nb\n\n\n"), "a\n\nb")


class Store(unittest.TestCase):
    def setUp(self) -> None:
        self.root = repository()
        (self.root / "README.md").write_text(GUIDE)
        (self.root / "vendor").mkdir()
        (self.root / "vendor" / "OTHER.md").write_text("# Not ours\n")
        (self.root / "GLOSSARY.md").write_text("# Shop\n\n## Language\n\n**Till**:\nWhere money is kept.\n")
        self.store = approvals.Store(self.root)

    def status(self) -> dict:
        return {s["key"]: s["status"] for s in self.store.file_status("README.md")}

    def test_context_is_every_markdown_file_but_vendored_ones_and_the_glossary(self) -> None:
        self.assertEqual(approvals.context_files(self.root), ["README.md"])

    def test_a_section_is_new_then_approved_then_changed_when_its_text_moves(self) -> None:
        self.assertEqual(set(self.status().values()), {"new"})
        section = next(s for s in self.store.file_status("README.md") if s["key"] == "Shop › Opening hours")
        self.store.approve({"path": "README.md", "key": section["key"], "text": section["text"]})
        self.assertEqual(self.status()["Shop › Opening hours"], "approved")
        (self.root / "README.md").write_text(GUIDE.replace("Nine to five.", "Ten to six."))
        changed = next(s for s in self.store.file_status("README.md") if s["key"] == "Shop › Opening hours")
        self.assertEqual(changed["status"], "changed")
        self.assertIn("Nine to five.", changed["approved"])

    def test_an_approval_of_text_that_changed_on_disk_is_refused(self) -> None:
        with self.assertRaises(approvals.Conflict):
            self.store.approve({"path": "README.md", "key": "Shop", "text": "## Shop\n\nsomething else"})

    def test_approving_a_whole_file_and_pruning_sections_that_left_it(self) -> None:
        seen = {s["key"]: s["text"] for s in self.store.file_status("README.md")}
        self.store.approve_file({"path": "README.md", "sections": seen})
        self.assertEqual(set(self.status().values()), {"approved"})
        (self.root / "README.md").write_text("# Shop\n\nHow the shop works.\n")
        self.store.approve({"path": "README.md", "key": "Shop", "text": "# Shop\n\nHow the shop works."})
        self.assertEqual(list(json.loads((self.root / approvals.STORE).read_text())["files"]["README.md"]), ["Shop"])

    def test_old_glossary_state_moves_into_the_store(self) -> None:
        (self.root / ".glossary.json").write_text(json.dumps({"approved": {"Till": {
            "name": "Till", "aliases": "", "definition": "Where money is kept.", "avoid": ""}}, "comments": []}))
        self.assertEqual(next(f for f in self.store.summary() if f["path"] == "GLOSSARY.md")["approved"], 1)
        self.store.write(self.store.read())
        self.assertFalse((self.root / ".glossary.json").exists())
        self.assertIn("Till", json.loads((self.root / approvals.STORE).read_text())["glossary"]["approved"])

    def test_unreviewed_terms_of_the_glossary(self) -> None:
        self.assertEqual([t["key"] for t in self.store.unreviewed("GLOSSARY.md")], ["Till"])

    def test_comments_and_the_agents_reply(self) -> None:
        comment = self.store.comment({"path": "README.md", "key": "Shop", "text": "Hours are wrong"})
        self.assertEqual([c["id"] for c in self.store.open_comments()], [comment["id"]])
        self.store.reply(comment["id"], "Fixed the hours")
        self.assertEqual(self.store.open_comments(), [])
        thread = next(s for s in self.store.file_status("README.md") if s["key"] == "Shop")["comments"]
        self.assertEqual([c["by"] for c in thread], ["user", "agent"])


class Server(unittest.TestCase):
    def setUp(self) -> None:
        self.root = repository()
        (self.root / "README.md").write_text(GUIDE)
        review.Handler.store = approvals.Store(self.root)
        review.Handler.project = review.glossary.Project(self.root)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), review.Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def post(self, path: str, body: dict, header: bool = True) -> int:
        request = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json",
                                                  **({review.HEADER: "1"} if header else {})})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_the_screen_lists_files_and_approves_a_section(self) -> None:
        with urllib.request.urlopen(self.url + "/api/review/files") as response:
            self.assertEqual(json.load(response)["files"][0]["path"], "README.md")
        with urllib.request.urlopen(self.url + "/api/review/file?path=README.md") as response:
            section = json.load(response)["sections"][1]
        self.assertEqual(self.post("/api/review/approve", {"path": "README.md", "key": section["key"],
                                                            "text": section["text"]}), 200)
        self.assertEqual(self.post("/api/review/approve", {"path": "README.md", "key": section["key"],
                                                            "text": section["text"]}, header=False), 403)

    def test_the_search_finds_sections_and_terms_those_with_the_words_in_their_name_first(self) -> None:
        (self.root / "GLOSSARY.md").write_text("## Language\n\n**Till**:\n_Aliases_: Register\nWhere the shop takes money.\n")
        (self.root / "HOURS.md").write_text("# Till opening\n\nAt nine.\n\n# Closing\n\nCount the till\nat six.\n")

        def search(query: str) -> list[tuple]:
            with urllib.request.urlopen(f"{self.url}/api/review/search?q={urllib.parse.quote(query)}") as response:
                return [(match["path"], match["heading"], match["line"]) for match in json.load(response)["matches"]]

        self.assertEqual(search("till"), [("GLOSSARY.md", "Till", ""), ("HOURS.md", "Till opening", ""),
                                          ("HOURS.md", "Closing", "Count the till")])
        self.assertEqual(search("register"), [("GLOSSARY.md", "Till", "Register")])
        self.assertEqual(search("till six"), [("HOURS.md", "Closing", "Count the till")])
        self.assertEqual(search(" "), [])

    def test_the_undo_of_an_approval_keeps_the_text_approved_before_it(self) -> None:
        store = review.Handler.store
        store.approve({"path": "README.md", "key": "Shop"})
        (self.root / "README.md").write_text(GUIDE.replace("How the shop works.", "How the shop sells."))

        def shop_section() -> dict:
            return next(section for section in store.file_status("README.md") if section["key"] == "Shop")

        rewritten_shop = shop_section()
        self.assertEqual(rewritten_shop["status"], "changed")
        self.post("/api/review/approve", {"path": "README.md", "key": "Shop", "text": rewritten_shop["text"]})
        self.assertEqual(shop_section()["status"], "approved")
        self.post("/api/review/approve", {"path": "README.md", "key": "Shop", "text": rewritten_shop["text"],
                                          "approved": False, "before": rewritten_shop["approved"]})
        self.assertEqual(shop_section(), rewritten_shop)


if __name__ == "__main__":
    unittest.main()
