#!/usr/bin/env python3
"""Disabling parts of a context file on the Context screen, and putting them back. Run with
`python3 -I -m unittest discover -p 'test_*.py'`."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import approvals  # noqa: E402
import disabled  # noqa: E402

RULES = """# Rules

- Run the tests before committing.
- Never push to main.
  Open a pull request instead.
- Write commit messages in English.

Keep diffs small and focused on one change.
"""


class Disabling(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.rules = self.root / "AGENTS.md"
        self.rules.write_text(RULES)
        self.store = approvals.Store(self.root)

    def tearDown(self) -> None:
        self.folder.cleanup()

    def disable_lines(self, first_line: int, last_line: int) -> None:
        lines = self.rules.read_text().split("\n")
        self.store.disable({"path": "AGENTS.md", "start": {"line": first_line, "column": 0},
                            "end": {"line": last_line + 1, "column": 0},
                            "text": "\n".join(lines[first_line - 1:last_line])})

    def parts(self) -> list[dict]:
        return disabled.read(self.root)["parts"]

    def test_a_disabled_instruction_leaves_the_file_and_comes_back_in_place(self) -> None:
        self.disable_lines(4, 5)
        self.assertNotIn("Never push", self.rules.read_text())
        self.assertEqual(self.parts()[0]["text"], "- Never push to main.\n  Open a pull request instead.\n")
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"]})
        self.assertEqual(self.rules.read_text(), RULES)
        self.assertEqual(self.parts(), [])

    def test_a_selection_inside_a_line_leaves_no_double_space(self) -> None:
        self.store.disable({"path": "AGENTS.md", "start": {"line": 8, "column": 17}, "end": {"line": 8, "column": 28},
                            "text": "and focused"})
        self.assertIn("Keep diffs small on one change.", self.rules.read_text())
        found, lost = disabled.layout(self.root, "AGENTS.md", self.rules.read_text())
        self.assertEqual((found[0]["line"], found[0]["column"], lost), (8, 17, []))
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"]})
        self.assertEqual(self.rules.read_text(), RULES)

    def test_the_comparison_of_a_changed_section_leaves_out_the_parts_disabled_since(self) -> None:
        self.store.approve({"path": "AGENTS.md", "key": "Rules"})
        self.rules.write_text(RULES.replace("in English", "in plain English"))
        self.disable_lines(4, 5)
        self.store.disable({"path": "AGENTS.md", "start": {"line": 6, "column": 17}, "end": {"line": 6, "column": 28}, "text": "and focused"})
        [section] = self.store.file_status("AGENTS.md")
        self.assertIn("Never push to main.", section["approved"])
        self.assertEqual(section["compared"], RULES.strip().replace("- Never push to main.\n  Open a pull request instead.\n", "").replace("small and focused on", "small on"))

    def test_neighbouring_parts_come_back_in_any_order(self) -> None:
        self.disable_lines(3, 3)
        self.disable_lines(3, 4)  # "Never push…", now on line 3
        first, second = self.parts()
        self.store.enable({"path": "AGENTS.md", "id": first["id"]})
        self.assertIn("- Run the tests before committing.\n- Write commit", self.rules.read_text())
        self.store.enable({"path": "AGENTS.md", "id": second["id"]})
        self.assertEqual(self.rules.read_text(), RULES)
        self.disable_lines(3, 3)
        self.disable_lines(3, 4)
        first, second = self.parts()
        self.store.enable({"path": "AGENTS.md", "id": second["id"]})
        self.store.enable({"path": "AGENTS.md", "id": first["id"]})
        self.assertEqual(self.rules.read_text(), RULES)

    def test_neighbouring_parts_show_in_the_order_of_the_file_whichever_was_disabled_first(self) -> None:
        for first_lines, second_lines in (((3, 3), (3, 4)), ((4, 5), (3, 3))):
            self.disable_lines(*first_lines)
            self.disable_lines(*second_lines)
            shown_parts, _ = disabled.layout(self.root, "AGENTS.md", self.rules.read_text())
            self.assertEqual([part["text"].split("\n")[0] for part in shown_parts], ["- Run the tests before committing.", "- Never push to main."])
            for part in self.parts():
                self.store.enable({"path": "AGENTS.md", "id": part["id"]})

    def test_a_part_finds_its_place_after_the_file_changed_around_it(self) -> None:
        self.disable_lines(6, 6)
        self.rules.write_text("Intro added by the agent.\n\n" + self.rules.read_text() + "\n## More\n\nText.\n")
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"]})
        self.assertIn("  Open a pull request instead.\n- Write commit messages in English.\n\nKeep",
                      self.rules.read_text())

    def test_a_part_keeps_its_place_when_only_one_side_of_it_changed(self) -> None:
        self.disable_lines(4, 5)
        self.rules.write_text(self.rules.read_text().replace("before committing.", "before every commit."))
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"]})
        self.assertIn("every commit.\n- Never push to main.\n  Open a pull request instead.\n- Write", self.rules.read_text())
        self.disable_lines(4, 5)
        self.rules.write_text(self.rules.read_text().replace("- Write commit messages", "- Write all commit messages"))
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"]})
        self.assertIn("every commit.\n- Never push to main.\n", self.rules.read_text())

    def test_a_span_at_the_end_of_a_rewritten_paragraph_asks_for_its_place(self) -> None:
        self.store.disable({"path": "AGENTS.md", "start": {"line": 8, "column": 29}, "end": {"line": 8, "column": 43},
                            "text": "on one change."})
        self.rules.write_text(self.rules.read_text().replace("Keep diffs small and focused", "A rewritten closing"))
        self.assertEqual(len(disabled.layout(self.root, "AGENTS.md", self.rules.read_text())[1]), 1)

    def test_a_span_whose_line_was_rewritten_asks_for_its_place_though_the_next_lines_are_the_same(self) -> None:
        self.store.disable({"path": "AGENTS.md", "start": {"line": 6, "column": 24}, "end": {"line": 6, "column": 35},
                            "text": "in English."})
        self.rules.write_text(self.rules.read_text().replace("- Write commit messages", "- Sign every commit,"))
        self.assertEqual(len(disabled.layout(self.root, "AGENTS.md", self.rules.read_text())[1]), 1)

    def test_a_part_with_text_put_between_its_sides_asks_for_its_place(self) -> None:
        self.disable_lines(4, 5)
        self.rules.write_text(self.rules.read_text().replace("committing.\n", "committing.\n- Lint first.\n"))
        self.assertEqual(len(disabled.layout(self.root, "AGENTS.md", self.rules.read_text())[1]), 1)

    def test_a_part_whose_place_is_gone_is_lost_and_goes_after_the_line_picked(self) -> None:
        self.disable_lines(6, 6)
        self.rules.write_text("# Rules\n\nEverything was rewritten.\n")
        part_id = self.parts()[0]["id"]
        self.assertEqual(disabled.layout(self.root, "AGENTS.md", self.rules.read_text())[1][0]["id"], part_id)
        with self.assertRaises(approvals.LostPlace):
            self.store.enable({"path": "AGENTS.md", "id": part_id})
        with self.assertRaises(approvals.Conflict):
            self.store.enable({"path": "AGENTS.md", "id": part_id, "after_line": 3, "line_text": "Something else."})
        self.store.enable({"path": "AGENTS.md", "id": part_id, "after_line": 1, "line_text": "# Rules"})
        self.assertEqual(self.rules.read_text(),
                         "# Rules\n- Write commit messages in English.\n\nEverything was rewritten.\n")
        self.disable_lines(2, 2)
        self.rules.write_text("Rewritten again.\n")
        self.store.enable({"path": "AGENTS.md", "id": self.parts()[0]["id"], "after_line": 0, "line_text": ""})
        self.assertEqual(self.rules.read_text(), "- Write commit messages in English.\nRewritten again.\n")

    def test_the_only_text_of_a_file_comes_back_from_its_lost_parts(self) -> None:
        self.rules.write_text("- Answer briefly.\n")
        self.disable_lines(1, 1)
        self.assertEqual(self.store.file_status("AGENTS.md"), [])
        lost_parts = self.store.lost_parts("AGENTS.md")
        self.assertEqual([part["text"] for part in lost_parts], ["- Answer briefly."])
        self.store.enable({"path": "AGENTS.md", "id": lost_parts[0]["id"], "after_line": 0, "line_text": ""})
        self.assertEqual(self.rules.read_text(), "- Answer briefly.\n")
        self.assertEqual(self.store.lost_parts("AGENTS.md"), [])

    def test_a_stale_page_cannot_cut_text_the_file_no_longer_holds(self) -> None:
        with self.assertRaises(approvals.Conflict):
            self.store.disable({"path": "AGENTS.md", "start": {"line": 3, "column": 0},
                                "end": {"line": 4, "column": 0}, "text": "- Run the linter."})
        self.assertEqual(self.rules.read_text(), RULES)
        with self.assertRaises(approvals.Invalid):
            self.store.disable({"path": "../outside.md", "start": {"line": 1, "column": 0},
                                "end": {"line": 2, "column": 0}, "text": "x"})

    def test_an_approved_section_stays_approved_through_a_disable(self) -> None:
        section = self.store.file_status("AGENTS.md")[0]
        self.store.approve({"path": "AGENTS.md", "key": section["key"], "text": section["text"]})
        self.disable_lines(3, 3)
        section_after_disable = self.store.file_status("AGENTS.md")[0]
        self.assertEqual(section_after_disable["status"], "approved")
        self.assertEqual(section_after_disable["disabled"][0]["after_line"], 2)
        self.assertEqual(section_after_disable["lines"][0], {"number": 3, "text": "- Never push to main."})


if __name__ == "__main__":
    unittest.main()
