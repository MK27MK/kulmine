#!/usr/bin/env python3
"""Approving the elements of a file one by one, and undoing it. Run with `python3 -I -m unittest discover -p 'test_*.py'`."""

from __future__ import annotations

import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals  # noqa: E402

GUIDE = """# Shop

## Costs

Free above 50 euros.

- Standard takes five days.
  - Italy takes three.
- Express takes one day.

### Returns

Send it back.
"""
COSTS = "Shop › Costs"
WORDS = "cart order price ship free pay card tax note sum day buyer".split()


class Project(unittest.TestCase):
    """A made-up project with one markdown file, `GUIDE.md`."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.guide = self.root / "GUIDE.md"
        self.guide.write_text(GUIDE)
        self.store = approvals.Store(self.root)

    def leave_git_out(self) -> None:
        """Answer the list of files without git, for a test of hundreds of requests."""
        files_patch = mock.patch.object(approvals, "context_files", return_value=["GUIDE.md"])
        files_patch.start()
        self.addCleanup(files_patch.stop)

    def section(self, key: str) -> dict:
        return next(section for section in self.store.file_status("GUIDE.md") if section["key"] == key)

    def approve(self, key: str, names: list[str] | None = None, **choices) -> dict:
        """Approve the elements with these names, or the whole section without `names`."""
        section = self.section(key)
        element_ids = None if names is None else [element["id"] for element in section["elements"] if element["name"] in names]
        return self.approve_ids(key, element_ids, **choices)

    def approve_ids(self, key: str, element_ids: list[str] | None, **choices) -> dict:
        return self.store.approve({"path": "GUIDE.md", "sections": {
            key: {"text": self.section(key)["text"], "elements": element_ids}}, **choices})["replaced"]

    def element_statuses(self, key: str) -> dict[str, str]:
        return {element["name"]: element["status"] for element in self.section(key)["elements"]}

    def stored_state(self) -> dict:
        return json.loads((self.root / ".kulmine" / approvals.STORE).read_text())

    def stored_bytes(self) -> bytes | None:
        path = self.root / ".kulmine" / approvals.STORE
        return path.read_bytes() if path.exists() else None


class ApprovingElements(Project):
    def test_the_answer_places_each_section_and_element_in_the_file(self) -> None:
        costs = self.section(COSTS)
        self.assertEqual((costs["level"], costs["parent"], costs["status"], costs["compared"], costs["is_first_review"]),
                         (2, "Shop", "new", None, True))
        self.assertEqual([(element["name"], element["depth"], element["first"], element["last"]) for element in costs["elements"]],
                         [("Free above 50 euros.", 0, 5, 5), ("Standard takes five days.", 0, 7, 7), ("Italy takes three.", 1, 8, 8),
                          ("Express takes one day.", 0, 9, 9)])

    def test_a_first_review_ends_when_every_element_is_approved(self) -> None:
        self.approve(COSTS, ["Free above 50 euros.", "Italy takes three."])
        costs = self.section(COSTS)
        self.assertEqual((costs["status"], costs["is_first_review"]), ("new", True))
        self.assertEqual(costs["compared"], "## Costs\n\nFree above 50 euros.\n\n  - Italy takes three.")
        self.assertEqual(self.stored_state()["files"], {})
        self.approve(COSTS, ["Standard takes five days.", "Express takes one day."])
        self.assertEqual((self.section(COSTS)["status"], self.section(COSTS)["is_first_review"]), ("approved", False))
        self.assertEqual(self.stored_state()["files"], {"GUIDE.md": {COSTS: self.section(COSTS)["text"]}})
        self.assertNotIn("partly", self.stored_state())

    def test_the_approved_version_of_a_changed_element_is_in_the_text_to_compare(self) -> None:
        self.approve(COSTS)
        self.guide.write_text(GUIDE.replace("50 euros", "60 euros").replace("- Express takes one day.\n", ""))
        costs = self.section(COSTS)
        compared_lines = costs["compared"].split("\n")
        self.assertEqual([(element["name"], element["status"], compared_lines[element["before"]["first"] - 1])
                          for element in costs["elements"] if element["before"]],
                         [("Free above 60 euros.", "changed", "Free above 50 euros."),
                          ("Express takes one day.", "removed", "- Express takes one day.")])
        self.approve(COSTS, ["Free above 60 euros."])
        self.assertEqual(self.section(COSTS)["status"], "changed")
        self.approve(COSTS, ["Express takes one day."])
        self.assertEqual(self.section(COSTS)["status"], "approved")

    def test_a_heading_with_only_subsections_follows_them(self) -> None:
        self.assertEqual(self.section("Shop")["status"], "new")
        self.approve(COSTS)
        self.assertEqual(self.section("Shop")["status"], "changed")
        self.assertEqual([(file["approved"], file["changed"], file["new"]) for file in self.store.summary()], [(1, 0, 1)])
        self.approve(f"{COSTS} › Returns")
        self.assertEqual(self.section("Shop")["status"], "approved")

    def test_taking_back_an_element_compares_it_with_the_earlier_approval(self) -> None:
        self.approve(COSTS)
        self.guide.write_text(GUIDE.replace("50 euros", "60 euros"))
        earlier_texts = self.approve(COSTS, ["Free above 60 euros."])
        self.approve(COSTS, ["Free above 60 euros."], approved=False, earlier=earlier_texts)
        self.assertEqual(self.element_statuses(COSTS)["Free above 60 euros."], "changed")
        self.approve(COSTS, ["Italy takes three."], approved=False)
        self.assertEqual(self.element_statuses(COSTS), {
            "Free above 60 euros.": "changed", "Standard takes five days.": "approved", "Italy takes three.": "new",
            "Express takes one day.": "approved"})

    def test_one_approval_settles_both_places_of_a_moved_element(self) -> None:
        self.guide.write_text("# Notes\n\nOne.\n\nTwo.\n\nThree.\n")
        self.approve("Notes")
        self.guide.write_text("# Notes\n\nTwo.\n\nThree.\n\nOne.\n")
        self.approve_ids("Notes", [element["id"] for element in self.section("Notes")["elements"] if element["status"] == "new"])
        self.assertEqual(self.section("Notes")["status"], "approved")

    def test_the_second_of_two_equal_paragraphs_is_approved_alone(self) -> None:
        self.guide.write_text("# Notes\n\nSame.\n\nOther.\n\nSame.\n")
        last_id = self.section("Notes")["elements"][-1]["id"]
        self.approve_ids("Notes", [last_id])
        self.assertEqual([element["status"] for element in self.section("Notes")["elements"]], ["new", "new", "approved"])
        self.assertEqual(self.section("Notes")["compared"], "# Notes\n\nSame.")
        self.approve("Notes")
        self.approve_ids("Notes", [last_id], approved=False)
        self.assertEqual([element["status"] for element in self.section("Notes")["elements"]], ["approved", "approved", "new"])

    def test_approving_the_loss_of_every_element_approves_the_heading_left(self) -> None:
        self.guide.write_text("# Notes\n\nOne.\n\nTwo.\n")
        self.approve("Notes")
        self.guide.write_text("# Notes\n")
        self.approve("Notes", ["One."])
        self.assertEqual(self.section("Notes")["status"], "changed")
        self.approve("Notes", ["Two."])
        self.assertEqual(self.section("Notes")["status"], "approved")

    def test_an_unknown_element_refuses_the_whole_request(self) -> None:
        with self.assertRaises(approvals.Conflict):
            self.approve_ids(COSTS, ["gone"])
        self.assertIsNone(self.stored_bytes())

    def test_a_windows_file_counts_its_lines_like_any_other(self) -> None:
        self.guide.write_bytes(GUIDE.replace("\n", "\r\n").encode())
        self.approve(COSTS, ["Express takes one day."])
        self.assertEqual([(element["first"], element["status"]) for element in self.section(COSTS)["elements"]],
                         [(5, "new"), (7, "new"), (8, "new"), (9, "approved")])

    def test_an_empty_file_has_no_section(self) -> None:
        self.guide.write_text("")
        self.assertEqual(self.store.file_status("GUIDE.md"), [])
        self.assertEqual([(file["approved"], file["changed"], file["new"]) for file in self.store.summary()], [(0, 0, 0)])

    def test_the_approvals_of_two_files_stay_apart(self) -> None:
        (self.root / "NOTES.md").write_text(GUIDE)
        self.approve(COSTS, ["Express takes one day."])
        costs_text = self.section(COSTS)["text"]
        self.store.approve({"path": "NOTES.md", "sections": {COSTS: {"text": costs_text, "elements": None}}})
        self.assertEqual((list(self.stored_state()["files"]), list(self.stored_state()["partly"])), (["NOTES.md"], ["GUIDE.md"]))


def random_words(generator: random.Random) -> str:
    return " ".join(generator.choice(WORDS) for _ in range(generator.randint(2, 6)))


def random_block(generator: random.Random) -> list[str]:
    kind = generator.choice(["paragraph", "paragraph", "list", "list", "table", "code", "quote", "rule", "repeated"])
    if kind == "list":
        depths = [0] + [generator.randint(0, 2) for _ in range(generator.randint(0, 4))]
        depths = [min(depth, index) for index, depth in enumerate(depths)]
        return ["  " * depth + "- " + random_words(generator) for depth in depths]
    return {"paragraph": [random_words(generator) for _ in range(generator.randint(1, 3))],
            "table": ["| a | b |", "|---|---|", *(f"| {random_words(generator)} | {random_words(generator)} |" for _ in range(3))],
            "code": ["```", "# " + random_words(generator), "- " + random_words(generator), "", "```"],
            "quote": ["> " + random_words(generator)], "rule": ["---"], "repeated": ["The same words."]}[kind]


def random_file(generator: random.Random) -> str:
    """A made-up markdown file with every kind of element."""
    lines = ["---", "name: " + random_words(generator), "paths:", "  - src/**", "---", ""] if generator.random() < 0.3 else []
    for index in range(generator.randint(1, 4)):
        lines += ["#" * generator.randint(1, 3) + f" {random_words(generator)}", ""] if index or generator.random() < 0.7 else []
        for _ in range(generator.randint(0, 4)):
            lines += [*random_block(generator), *[""] * generator.randint(0, 2)]
    return "\n".join(lines) + "\n"


def random_edit(generator: random.Random, source: str) -> str:
    """The file with a few lines inserted, deleted, reworded or swapped."""
    lines = source.split("\n")
    for _ in range(generator.randint(1, 4)):
        index, other_index = generator.randrange(len(lines)), generator.randrange(len(lines))
        change = generator.choice(["insert", "delete", "reword", "swap", "space"])
        if change == "insert":
            lines.insert(index, generator.choice(["", "- "]) + random_words(generator))
        elif change == "delete" and len(lines) > 2:
            lines.pop(index)
        elif change == "reword" and lines[index].strip():
            lines[index] += " " + generator.choice(WORDS)
        elif change == "swap":
            lines[index], lines[other_index] = lines[other_index], lines[index]
        else:
            lines.insert(index, "")
    return "\n".join(lines)


class RandomFiles(Project):
    def setUp(self) -> None:
        super().setUp()
        self.leave_git_out()

    def write_random_file(self, generator: random.Random) -> None:
        """Write a random file, approve some of it and edit it."""
        for path in (self.root / ".kulmine").glob("*.json"):
            path.unlink()
        self.guide.write_text(random_file(generator))
        self.approve_some(generator)
        self.guide.write_text(random_edit(generator, self.guide.read_text()))
        self.approve_some(generator)

    def approve_some(self, generator: random.Random) -> None:
        for section in self.store.file_status("GUIDE.md"):
            if generator.random() < 0.3:
                self.approve(section["key"])
            elif generator.random() < 0.6:
                self.approve_ids(section["key"], [element["id"] for element in section["elements"] if generator.random() < 0.5])

    def test_approving_every_element_approves_the_section_and_undo_gives_back_each_state(self) -> None:
        for seed in range(18):
            generator = random.Random(seed)
            self.write_random_file(generator)
            for key in [section["key"] for section in self.store.file_status("GUIDE.md") if section["elements"]]:
                with self.subTest(seed=seed, key=key):
                    steps = []
                    while waiting := [element for element in self.section(key)["elements"] if element["status"] != "approved"]:
                        chosen_ids = [element["id"] for element in generator.sample(waiting, generator.randint(1, len(waiting)))]
                        approved_ids = {element["id"] for element in self.section(key)["elements"] if element["status"] == "approved"}
                        steps.append((self.stored_bytes(), self.approve_ids(key, chosen_ids)))
                        status_by_id = {element["id"]: element["status"] for element in self.section(key)["elements"]}
                        self.assertLessEqual({status_by_id.get(element_id, "approved") for element_id in {*approved_ids, *chosen_ids}},
                                             {"approved"})
                    self.assertEqual(self.section(key)["status"], "approved")
                    for bytes_before, replaced_texts in reversed(steps):
                        self.store.restore_approvals({"path": "GUIDE.md", "approvals": replaced_texts})
                        if bytes_before is not None:
                            self.assertEqual(self.stored_bytes(), bytes_before)

    def test_approvals_of_whole_sections_keep_their_meaning(self) -> None:
        """The store of earlier versions of kulmine holds the texts of whole sections alone."""
        for seed in range(40):
            generator = random.Random(seed)
            self.guide.write_text(random_file(generator))
            approved_text_by_key = {section.key: section.text for section in approvals.sections(self.guide.read_text())
                                    if generator.random() < 0.5}
            (self.root / ".kulmine").mkdir(exist_ok=True)
            (self.root / ".kulmine" / approvals.STORE).write_text(json.dumps({"files": {"GUIDE.md": approved_text_by_key}}))
            for section in self.store.review_status("GUIDE.md"):
                with self.subTest(seed=seed, key=section["key"]):
                    self.assertEqual(section["status"], "approved" if section["key"] in approved_text_by_key else "new")


if __name__ == "__main__":
    unittest.main()
