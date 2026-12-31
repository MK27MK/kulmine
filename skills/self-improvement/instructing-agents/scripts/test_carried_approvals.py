#!/usr/bin/env python3
"""The approvals of a file through the disabling of its parts and their return. Run with
`python3 -I -m unittest discover -p 'test_*.py'`."""

from __future__ import annotations

import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals  # noqa: E402
import disabled  # noqa: E402
import test_section_review  # noqa: E402

RULES = """# Rules

- Run the tests.
- Never push to main.
- Write commits in English.

Keep each change small and focused.

## Style

Use plain words.
"""


class Carrying(test_section_review.Project):
    def setUp(self) -> None:
        super().setUp()
        self.guide.write_text(RULES)

    def disable(self, first_line: int, last_line: int) -> str:
        """Disable whole lines and return the id of the part."""
        lines = [line.rstrip("\r") for line in self.guide.read_bytes().decode().split("\n")]
        return self.store.disable({"path": "GUIDE.md", "text": "\n".join(lines[first_line - 1:last_line]),
                                   "start": {"line": first_line, "column": 0}, "end": {"line": last_line + 1, "column": 0}})["id"]

    def disable_words(self, words: str) -> str:
        lines = self.guide.read_text().split("\n")
        line = next(number for number, text in enumerate(lines, 1) if words in text)
        column = lines[line - 1].index(words)
        return self.store.disable({"path": "GUIDE.md", "start": {"line": line, "column": column},
                                   "end": {"line": line, "column": column + len(words)}, "text": words})["id"]

    def enable(self, part_id: str, **place) -> None:
        self.store.enable({"path": "GUIDE.md", "id": part_id, **place})

    def test_the_elements_around_a_disabled_one_keep_their_state(self) -> None:
        self.approve("Rules", ["Run the tests.", "Never push to main."])
        part_id = self.disable(4, 4)
        self.assertEqual(self.element_statuses("Rules"), {
            "Run the tests.": "approved", "Write commits in English.": "new", "Keep each change small and focused.": "new"})
        self.enable(part_id)
        self.assertEqual(self.element_statuses("Rules"), {
            "Run the tests.": "approved", "Never push to main.": "approved", "Write commits in English.": "new",
            "Keep each change small and focused.": "new"})

    def test_an_unapproved_part_comes_back_to_review_in_a_section_approved_without_it(self) -> None:
        part_id = self.disable(4, 4)
        self.approve("Rules")
        self.enable(part_id)
        self.assertEqual(self.section("Rules")["status"], "changed")
        self.assertEqual([name for name, status in self.element_statuses("Rules").items() if status != "approved"], ["Never push to main."])

    def test_an_approved_part_comes_back_approved_after_another_approval(self) -> None:
        self.approve("Rules", ["Never push to main."])
        part_id = self.disable(4, 4)
        self.approve("Rules")
        self.enable(part_id)
        self.assertEqual(self.section("Rules")["status"], "approved")

    def test_an_approved_part_comes_back_approved_at_the_place_the_user_chose(self) -> None:
        self.approve("Rules", ["Never push to main."])
        part_id = self.disable(4, 4)
        self.guide.write_text("# Rules\n\nRewritten.\n\n## Style\n\nUse plain words.\n")
        self.enable(part_id, after_line=7, line_text="Use plain words.")
        self.assertEqual(self.element_statuses("Rules › Style"), {"Use plain words.": "new", "Never push to main.": "approved"})

    def test_words_cut_out_of_a_changed_paragraph_leave_it_changed(self) -> None:
        self.approve("Rules")
        self.guide.write_text(RULES.replace("Keep each change small", "Keep every change small"))
        part_id = self.disable_words("and focused.")
        [changed_element] = [element for element in self.section("Rules")["elements"] if element["status"] != "approved"]
        self.assertEqual(changed_element["status"], "changed")
        self.assertTrue(self.section("Rules")["compared"].endswith("\n\nKeep each change small"))
        self.enable(part_id)
        self.assertIn("Keep each change small and focused.", self.section("Rules")["compared"])

    def test_words_never_approved_come_back_to_review(self) -> None:
        part_id = self.disable_words("and focused")
        self.approve("Rules")
        self.enable(part_id)
        self.assertEqual([name for name, status in self.element_statuses("Rules").items() if status == "changed"],
                         ["Keep each change small and focused."])

    def test_a_whole_section_takes_its_approval_with_it(self) -> None:
        self.approve("Rules › Style")
        part_id = self.disable(9, 11)
        self.assertEqual([section["key"] for section in self.store.file_status("GUIDE.md")], ["Rules"])
        self.approve("Rules")
        self.enable(part_id)
        self.assertEqual({section["key"]: section["status"] for section in self.store.file_status("GUIDE.md")},
                         {"Rules": "approved", "Rules › Style": "approved"})

    def test_a_part_disabled_without_approvals_follows_its_section(self) -> None:
        """A part of an earlier version of kulmine, whose section kept in its approved text the part disabled since."""
        for is_section_approved in (True, False):
            with self.subTest(is_section_approved=is_section_approved):
                self.guide.write_text(RULES)
                self.approve("Rules")
                part_id = self.disable(4, 4)
                parts = disabled.read(self.root)
                del parts["parts"][0]["approvals"]
                disabled.write(self.root, parts, approvals.atomic)
                if not is_section_approved:
                    state = self.stored_state()
                    state["files"]["GUIDE.md"]["Rules"] = RULES.split("\n\n## Style")[0]
                    (self.root / ".kulmine" / approvals.STORE).write_text(json.dumps(state))
                    self.guide.write_text(self.guide.read_text().replace("Run the tests", "Run every test"))
                    self.assertNotIn("Never push", self.section("Rules")["compared"])
                self.enable(part_id)
                self.assertEqual(self.element_statuses("Rules")["Never push to main."], "approved")
                self.assertEqual(self.section("Rules")["status"], "approved" if is_section_approved else "changed")

    def has_approved_element(self) -> bool:
        return any(element["status"] == "approved" for section in self.store.file_status("GUIDE.md") for element in section["elements"])

    def random_cut(self, generator: random.Random) -> str | None:
        """Disable some whole lines, or some characters of one, and return the id of the part."""
        lines = [line.rstrip("\r") for line in self.guide.read_bytes().decode().split("\n")]
        first = generator.randrange(len(lines))
        end = min(len(lines), first + generator.randint(1, 5))
        start_column, end_column = sorted(generator.randint(0, len(lines[first])) for _ in range(2))
        is_whole_line = generator.random() < 0.6
        text = "\n".join(lines[first:end]) if is_whole_line else lines[first][start_column:end_column]
        if not text.strip():
            return None
        return self.store.disable({
            "path": "GUIDE.md", "text": text, "start": {"line": first + 1, "column": 0 if is_whole_line else start_column},
            "end": {"line": end + 1, "column": 0} if is_whole_line else {"line": first + 1, "column": end_column}})["id"]

    def test_a_random_part_comes_back_with_the_approvals_as_they_were(self) -> None:
        self.leave_git_out()
        for seed in range(40):
            generator = random.Random(seed)
            source = test_section_review.random_file(generator)
            self.guide.write_bytes(source.replace("\n", "\r\n").encode() if seed % 4 == 0 else source.encode())
            for section in self.store.file_status("GUIDE.md"):
                self.approve_ids(section["key"], [element["id"] for element in section["elements"] if generator.random() < 0.6])
            file_bytes, state_bytes = self.guide.read_bytes(), self.stored_bytes()
            has_approved_element = self.has_approved_element()
            part_id = self.random_cut(generator)
            if part_id is None:
                continue
            with self.subTest(seed=seed):
                if not has_approved_element:
                    self.assertFalse(self.has_approved_element())
                self.enable(part_id)
                self.assertEqual(self.guide.read_bytes(), file_bytes)
                self.assertEqual(self.stored_bytes(), state_bytes)


if __name__ == "__main__":
    unittest.main()
