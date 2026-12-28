#!/usr/bin/env python3
"""The approvals of a file and of its sections after a rename. Run with `python3 -I -m unittest discover -p 'test_*.py'`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import approvals  # noqa: E402

GUIDE = """# Shop

How the shop works on a normal day, from the first customer to the last.

## Opening hours

Nine to five on weekdays, ten to two on the days before a holiday.

## Returns

Within thirty days, with the receipt and the unopened box.

### Receipts

Keep them.
"""


class RenamedApprovals(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.store = approvals.Store(self.root)
        self.write("docs/guide.md", GUIDE)
        self.approve("docs/guide.md")

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def rename(self, old_path: str, path: str, text: str = GUIDE) -> None:
        (self.root / old_path).unlink()
        self.write(path, text)

    def approve(self, path: str, elements_by_key: dict[str, list[str]] | None = None) -> None:
        self.store.approve({"path": path, "sections": {
            section["key"]: {"text": section["text"], "elements": elements_by_key and elements_by_key[section["key"]]}
            for section in self.store.file_status(path) if not elements_by_key or section["key"] in elements_by_key}})

    def statuses(self, path: str) -> dict[str, str]:
        return {section["key"]: section["status"] for section in self.store.file_status(path)}

    def section(self, path: str, key: str) -> dict:
        return next(section for section in self.store.file_status(path) if section["key"] == key)

    def saved_state(self) -> dict:
        return json.loads(self.store.path.read_text(encoding="utf-8"))

    def test_a_renamed_file_stays_approved(self) -> None:
        self.rename("docs/guide.md", "manual/shop.md")
        self.assertEqual(set(self.statuses("manual/shop.md").values()), {"approved"})
        [counts] = self.store.summary()
        self.assertEqual((counts["path"], counts["approved"], counts["new"]), ("manual/shop.md", 4, 0))

    def test_a_changed_section_of_a_renamed_file_shows_its_approved_text(self) -> None:
        self.rename("docs/guide.md", "manual/shop.md", GUIDE.replace("thirty days", "sixty days"))
        self.assertEqual(self.statuses("manual/shop.md"), {
            "Shop": "approved", "Shop › Opening hours": "approved", "Shop › Returns": "changed",
            "Shop › Returns › Receipts": "approved"})
        self.assertIn("thirty days", self.section("manual/shop.md", "Shop › Returns")["compared"])

    def test_another_file_gets_no_approvals_from_a_deleted_one(self) -> None:
        self.rename("docs/guide.md", "docs/prices.md", "# Prices\n\nA pear costs one euro.\n")
        self.assertEqual(self.statuses("docs/prices.md"), {"Prices": "new"})

    def test_a_copy_gets_no_approvals_while_the_file_is_there(self) -> None:
        self.write("manual/shop.md", GUIDE)
        self.assertEqual(set(self.statuses("manual/shop.md").values()), {"new"})

    def test_a_text_moved_from_claude_md_to_agents_md_stays_approved(self) -> None:
        self.write("CLAUDE.md", GUIDE)
        self.approve("CLAUDE.md")
        self.write("AGENTS.md", GUIDE)
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.assertEqual(set(self.statuses("AGENTS.md").values()), {"approved"})
        self.assertEqual(set(self.statuses("CLAUDE.md").values()), {"new"})

    def move_into_agents_md(self, claude_text: str, agents_text: str) -> None:
        """Approve and comment both files, then move the text of the `CLAUDE.md` as `kulmine harness claude-md --move` does."""
        for path, text in (("CLAUDE.md", claude_text), ("AGENTS.md", agents_text)):
            self.write(path, text)
            self.approve(path)
            self.store.comment({"path": path, "key": self.store.file_status(path)[-1]["key"], "text": f"From {path}"})
        approvals.harness_files.move_text(self.root / "CLAUDE.md")

    def test_a_moved_text_joins_the_approvals_of_the_agents_md(self) -> None:
        self.move_into_agents_md(GUIDE, "# Till\n\nCount the coins at closing time.\n")
        # The next write saves the new places, and a later read finds them there.
        self.approve("docs/guide.md")
        self.assertEqual(self.statuses("AGENTS.md"), dict.fromkeys(
            ["Till", "Shop", "Shop › Opening hours", "Shop › Returns", "Shop › Returns › Receipts"], "approved"))
        state = json.loads((self.root / approvals.STORE).read_text(encoding="utf-8"))
        self.assertNotIn("CLAUDE.md", state["files"])
        self.assertEqual({(comment["path"], comment["key"]) for comment in state["comments"]},
                         {("AGENTS.md", "Till"), ("AGENTS.md", "Shop › Returns › Receipts")})

    def test_a_moved_text_under_a_title_the_agents_md_has_too_stays_approved(self) -> None:
        self.move_into_agents_md(GUIDE, "# Shop\n\nCount the coins at closing time.\n")
        statuses = self.statuses("AGENTS.md")
        self.assertEqual((len(statuses), set(statuses.values())), (5, {"approved"}))

    def test_a_moved_text_without_a_heading_stays_approved_in_the_section_it_joins(self) -> None:
        self.move_into_agents_md("@AGENTS.md\n\n- Run the tests before each commit.\n", "# Till\n\nCount the coins at closing time.\n")
        self.assertEqual(self.statuses("AGENTS.md"), {"Till": "approved"})
        self.assertEqual({comment["path"] for comment in self.store.read()["comments"]}, {"AGENTS.md"})

    def test_a_moved_text_never_approved_stays_to_review(self) -> None:
        self.write("AGENTS.md", "# Till\n\nCount the coins at closing time.\n")
        self.approve("AGENTS.md")
        self.write("CLAUDE.md", GUIDE)
        self.store.comment({"path": "CLAUDE.md", "key": "Shop › Returns", "text": "Too long"})
        approvals.harness_files.move_text(self.root / "CLAUDE.md")
        statuses = self.statuses("AGENTS.md")
        self.assertEqual((statuses.pop("Till"), set(statuses.values())), ("approved", {"new"}))
        self.assertEqual(self.store.read()["comments"][0]["path"], "AGENTS.md")

    def test_the_texts_of_two_claude_md_join_one_agents_md(self) -> None:
        texts_by_path = {"CLAUDE.md": GUIDE, ".claude/CLAUDE.md": "# Till\n\nCount the coins at closing time.\n"}
        for path, text in texts_by_path.items():
            self.write(path, text)
            self.approve(path)
        for path in texts_by_path:
            approvals.harness_files.move_text(self.root / path)
        statuses = self.statuses("AGENTS.md")
        self.assertEqual((len(statuses), set(statuses.values())), (5, {"approved"}))

    def test_an_approved_import_stays_with_its_claude_md(self) -> None:
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.approve("CLAUDE.md")
        self.write("shop/CLAUDE.md", "@AGENTS.md\n")
        self.assertEqual(set(self.statuses("CLAUDE.md").values()), {"approved"})
        self.assertEqual(set(self.statuses("shop/CLAUDE.md").values()), {"new"})

    def test_two_renamed_files_keep_their_own_approvals(self) -> None:
        self.write("docs/prices.md", "# Prices\n\nA pear costs one euro.\n")
        self.approve("docs/prices.md")
        self.rename("docs/guide.md", "manual/a.md")
        self.rename("docs/prices.md", "manual/b.md", "# Prices\n\nA pear costs one euro.\n")
        self.assertEqual({*self.statuses("manual/a.md").values(), *self.statuses("manual/b.md").values()}, {"approved"})

    def test_a_renamed_heading_and_the_sections_under_it_stay_approved(self) -> None:
        self.write("docs/guide.md", GUIDE.replace("# Shop", "# The shop").replace("## Returns", "## Refunds"))
        self.assertEqual(self.statuses("docs/guide.md"), {
            "The shop": "approved", "The shop › Opening hours": "approved", "The shop › Refunds": "approved",
            "The shop › Refunds › Receipts": "approved"})

    def test_a_renamed_section_with_another_text_shows_its_approved_text(self) -> None:
        self.write("docs/guide.md", GUIDE.replace("## Returns", "## Refunds").replace("thirty", "sixty"))
        section = self.section("docs/guide.md", "Shop › Refunds")
        self.assertEqual(section["status"], "changed")
        self.assertIn("thirty days", section["compared"])

    def test_a_rewritten_section_under_a_renamed_heading_shows_its_approved_text(self) -> None:
        self.write("docs/guide.md", GUIDE.replace("# Shop", "# The shop").replace("Keep them.", "Every sale prints one."))
        self.assertEqual(self.section("docs/guide.md", "The shop › Returns › Receipts")["compared"], "### Receipts\n\nKeep them.")

    def test_a_new_section_under_the_old_name_is_new(self) -> None:
        self.write("docs/guide.md", GUIDE.replace("## Returns", "## Returns\n\nAsk at the desk.\n\n## Refunds"))
        statuses = self.statuses("docs/guide.md")
        self.assertEqual((statuses["Shop › Returns"], statuses["Shop › Refunds"]), ("new", "approved"))

    def test_a_section_keeps_its_approval_when_the_one_before_it_with_the_same_name_goes(self) -> None:
        self.write("docs/guide.md", GUIDE + "\n## Returns\n\nOnline orders go back by post.\n")
        self.approve("docs/guide.md")
        first_returns = GUIDE[GUIDE.index("## Returns"):]
        self.write("docs/guide.md", GUIDE.replace(first_returns, "## Returns\n\nOnline orders go back by post.\n"))
        self.assertEqual(self.statuses("docs/guide.md")["Shop › Returns"], "approved")

    def test_a_new_section_gets_no_approval(self) -> None:
        self.write("docs/guide.md", GUIDE.replace("### Receipts\n\nKeep them.", "### Gifts\n\nNo card is needed for a present."))
        self.assertEqual(self.statuses("docs/guide.md")["Shop › Returns › Gifts"], "new")

    def test_a_partly_approved_section_follows_the_rename(self) -> None:
        steps = "# Steps\n\n- Open the till and count the cash.\n- Light the sign.\n"
        self.write("docs/steps.md", steps)
        first_element = self.section("docs/steps.md", "Steps")["elements"][0]["id"]
        self.approve("docs/steps.md", {"Steps": [first_element]})
        self.rename("docs/steps.md", "docs/opening.md", steps.replace("# Steps", "# Opening"))
        self.assertEqual([element["status"] for element in self.section("docs/opening.md", "Opening")["elements"]],
                         ["approved", "new"])

    def test_the_next_approval_saves_the_new_names(self) -> None:
        self.rename("docs/guide.md", "manual/shop.md", GUIDE.replace("## Returns", "## Refunds"))
        self.write("docs/prices.md", "# Prices\n\nA pear costs one euro.\n")
        self.approve("docs/prices.md")
        self.assertEqual(list(self.saved_state()["files"]), ["docs/prices.md", "manual/shop.md"])
        self.assertEqual(list(self.saved_state()["files"]["manual/shop.md"]), [
            "Shop", "Shop › Opening hours", "Shop › Refunds", "Shop › Refunds › Receipts"])

    def test_a_comment_follows_its_section(self) -> None:
        self.store.comment({"path": "docs/guide.md", "key": "Shop › Returns", "text": "Shorten this."})
        self.rename("docs/guide.md", "manual/shop.md", GUIDE.replace("## Returns", "## Refunds"))
        [thread] = self.store.threads(is_harness=False)
        self.assertEqual((thread["path"], thread["key"]), ("manual/shop.md", "Shop › Refunds"))
        self.assertEqual(self.section("manual/shop.md", "Shop › Refunds")["n_of_open_threads"], 1)


if __name__ == "__main__":
    unittest.main()
