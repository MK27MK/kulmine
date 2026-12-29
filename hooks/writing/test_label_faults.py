#!/usr/bin/env python3
"""The headings and labels `label_faults.py` sends back, the ones it lets pass, and kulmine's own files against it. Run
with `python3 -I -m unittest discover -s hooks/writing`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
sys.path.insert(0, str(HERE))
from check_written_text import CODE_SUFFIXES, JSON_SUFFIXES, PROSE  # noqa: E402
from label_faults import label_faults  # noqa: E402


def edit_decision(file: Path, tool_input: dict, tool_response: dict | None = None) -> dict | None:
    """The hook's answer after an edit of `file`. The file already holds the new text."""
    event = {"cwd": str(file.parent), "tool_input": {"file_path": str(file), **tool_input}, "tool_response": tool_response or {}}
    completed = subprocess.run([sys.executable, str(HERE / "check_written_text.py")], input=json.dumps(event),
                               capture_output=True, text=True, check=True)
    return json.loads(completed.stdout) if completed.stdout.strip() else None


class Labels(unittest.TestCase):
    def assert_faults(self, file_path: str, source: str, *labels: str) -> None:
        self.assertEqual(label_faults(file_path, source), list(labels), source)

    def test_a_noun_phrase_with_an_article_is_sent_back(self) -> None:
        for heading in ("The basket", "The price of a pear", "A cancelled order", "An order from two shops", "The shop's hours",
                        "The `price` field", "The API", "The map after each delivery", "The user's other shops"):
            self.assert_faults("/p/guide.md", f"# Guide\n\n## {heading}\n", heading)
        self.assert_faults("/p/guide.md", "## 2. The basket\n\n### Step 3: The payment\n", "The basket", "The payment")

    def test_a_possessive_without_a_noun_is_sent_back(self) -> None:
        for label in ("The shop's", "Your customers'", "Yours", "The shop's, for everyone who works in it"):
            self.assert_faults("/p/guide.md", f"## {label}\n", label)

    def test_a_sentence_passes(self) -> None:
        for heading in ("The order failed", "The tests pass", "The cache expires too early", "The basket is empty",
                        "A cancelled order lost its refund", "The orders in the queue wait", "The price of pears fell", "The shop opens at nine.",
                        "The team split the work", "The order, once paid, leaves the shop"):
            self.assert_faults("/p/guide.md", f"## {heading}\n")

    def test_names_quantities_and_labels_with_a_noun_pass(self) -> None:
        for heading in ("The Hague", "A Tale of Two Cities", "Levi's", "A to Z", "A few examples", "Theme", "Another shop",
                        "Your orders and the shop's", "Do's and Don'ts"):
            self.assert_faults("/p/guide.md", f"## {heading}\n")

    def test_italian_headings_pass(self) -> None:
        for heading in ("Il carrello", "La mappa del negozio", "I prezzi", "A casa", "A mano"):
            self.assert_faults("/p/guida.md", f"## {heading}\n\nIl negozio consegna la spesa per chi non esce di casa.\n")

    def test_labels_are_read_where_each_format_keeps_them(self) -> None:
        self.assert_faults("/p/guide.md", "---\ntitle: The basket\n---\n\n| The shop | Price |\n|---|---|\n| The market | 3 |\n\n"
                                          "- **The price:** in euros.\n- **The shop** opens at nine.\n",
                           "The basket", "The shop", "The price")
        self.assert_faults("/p/page.html", '<h2 class="a">The <em>basket</em></h2><p>The basket</p><nav aria-label="The shops"></nav>'
                                           '<script>const tab = {title: "The prices"};</script>', "The prices", "The basket", "The shops")
        self.assert_faults("/p/app.js", 'const tab = {title: "The basket", "aria-label": "The shops", hint: "The price"};\n'
                                        "panel.innerHTML = `<button>The payment</button><h2>The ${name}</h2>`;\n",
                           "The basket", "The shops", "The payment")
        self.assert_faults("/p/Shop.tsx", "return <main><h2 className={wide}>The basket</h2><h3>The {name}</h3></main>;\n", "The basket")
        self.assert_faults("/p/app.py", 'PAGE_TITLE = "The basket"\nowners = ["The shop\'s", "Customer"]\nowner = "the shop\'s"\n',
                           "The basket", "The shop's")
        self.assert_faults("/p/menu.json", '{"name": "The basket", "says": "The basket of the shop"}', "The basket")

    def test_code_in_markdown_and_tests_pass(self) -> None:
        self.assert_faults("/p/guide.md", "```bash\n# The basket\nmake basket\n```\n\nWrite `<h2>The basket</h2>`.\n")
        self.assert_faults("/p/test_app.py", 'title = "The basket"\n')

    def test_labels_the_file_had_or_the_user_typed_pass(self) -> None:
        self.assertEqual(label_faults("/p/guide.md", "## The basket\n\nPears.\n", "## The basket\n"), [])
        self.assertEqual(label_faults("/p/guide.md", "## The basket\n", user_words="Call the section \"The basket\""), [])


class Edits(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.guide = Path(folder.name) / "guide.md"

    def test_only_the_labels_an_edit_wrote_are_sent_back(self) -> None:
        self.guide.write_text("# Shop\n\n## The basket\n\nPears.\n\n## The payment\n")
        self.assertIsNone(edit_decision(self.guide, {"old_string": "Figs.", "new_string": "Pears."}))
        reason = edit_decision(self.guide, {"old_string": "Payment", "new_string": "The payment"})["reason"]
        self.assertIn('"The payment"', reason)
        self.assertNotIn('"The basket"', reason)

    def test_a_fence_around_the_edit_counts(self) -> None:
        self.guide.write_text("# Shop\n\n```bash\n# The basket\n```\n")
        self.assertIsNone(edit_decision(self.guide, {"old_string": "# Basket", "new_string": "# The basket"}))

    def test_a_write_is_compared_with_the_file_it_replaced(self) -> None:
        self.guide.write_text("# Shop\n\n## The basket\n")
        content = {"content": self.guide.read_text()}
        self.assertIsNone(edit_decision(self.guide, content, {"type": "update", "originalFile": "## The basket\n"}))
        self.assertIsNotNone(edit_decision(self.guide, content, {"type": "create", "originalFile": None}))


class OwnFiles(unittest.TestCase):
    def test_no_heading_or_label_of_kulmine_has_the_fault(self) -> None:
        """A label for people or a heading for the agent: the agent copies the style of the headings it reads."""
        files = [file for folder in ("app", "bin", "docs", "hooks", "rules", "skills") for file in (PLUGIN / folder).rglob("*")]
        faults_by_file = {str(file.relative_to(PLUGIN)): faults for file in [*files, *PLUGIN.glob("*.md")]
                          if file.suffix in PROSE | CODE_SUFFIXES | JSON_SUFFIXES and file.is_file()
                          and "node_modules" not in file.parts
                          and (faults := label_faults(str(file), file.read_text(encoding="utf-8")))}
        self.assertEqual(faults_by_file, {})


if __name__ == "__main__":
    unittest.main()
