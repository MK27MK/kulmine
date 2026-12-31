#!/usr/bin/env python3
"""The approvals and the comments of the text a `CLAUDE.md` moves into its `AGENTS.md` (`Store.move_claude_text`). Run with
`python3 -I -m unittest discover -p 'test_*.py'`."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import approvals  # noqa: E402

TILL = "# Till\n\nCount the coins at closing time.\n"
RETURNS = "# Shop\n\nHow the shop works.\n\n## Returns\n\nWithin thirty days.\n"


def rules(owner: str) -> str:
    return f"## Rules\n\n- {owner} one.\n- {owner} two.\n- {owner} three.\n"


class MovedClaudeText(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.store = approvals.Store(self.root)

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def approve(self, path: str, key: str | None = None, names: tuple[str, ...] = ()) -> None:
        """Approve a file, one of its sections, or the elements of the section with these words."""
        self.store.approve({"path": path, "sections": {section["key"]: {
            "text": section["text"], "elements": [
                element["id"] for element in section["elements"]
                if any(name in section["text"].splitlines()[element["first"] - section["line"]] for name in names)] if names else None}
            for section in self.store.file_status(path) if key in (None, section["key"])}})

    def comment(self, path: str, key: str, text: str, **passage) -> None:
        self.store.comment({"path": path, "key": key, "text": text, **passage})

    def move(self, path: str = "CLAUDE.md") -> None:
        self.store.move_claude_text(self.root / path)

    def status_by_section(self, path: str = "AGENTS.md") -> dict[str, str]:
        return {section["key"]: section["status"] for section in self.store.file_status(path)}

    def approved_lines(self) -> set[str]:
        lines = (self.root / "AGENTS.md").read_text(encoding="utf-8").splitlines()
        return {lines[element["first"] - 1] for section in self.store.file_status("AGENTS.md") for element in section["elements"]
                if element["status"] == "approved"}

    def place_by_comment(self) -> dict[str, tuple[str, str]]:
        return {comment["text"]: (comment["path"], comment["key"]) for comment in self.store.read()["comments"]}

    def test_the_moved_text_and_the_agents_md_keep_their_approvals_and_comments(self) -> None:
        self.write("CLAUDE.md", RETURNS)
        self.write("AGENTS.md", TILL)
        for path, key in (("CLAUDE.md", "Shop › Returns"), ("AGENTS.md", "Till")):
            self.approve(path)
            self.comment(path, key, f"From {path}")
        self.move()
        self.assertEqual(self.status_by_section(), {"Till": "approved", "Shop": "approved", "Shop › Returns": "approved"})
        self.assertEqual(self.place_by_comment(), {"From CLAUDE.md": ("AGENTS.md", "Shop › Returns"), "From AGENTS.md": ("AGENTS.md", "Till")})
        self.assertNotIn("CLAUDE.md", self.store.read()["files"])

    def test_a_part_approved_under_a_title_of_both_files_stays_with_its_text(self) -> None:
        self.write("CLAUDE.md", f"@AGENTS.md\n\n{rules('claude')}")
        self.write("AGENTS.md", rules("agents"))
        self.approve("CLAUDE.md", "Rules", ("one", "two"))
        self.move()
        self.assertEqual(self.approved_lines(), {"- claude one.", "- claude two."})
        self.assertEqual(self.status_by_section(), {"Rules": "new", "Rules (2)": "new"})

    def test_an_edit_after_the_move_leaves_the_other_approvals(self) -> None:
        self.write("CLAUDE.md", rules("claude"))
        self.write("AGENTS.md", rules("agents"))
        self.approve("CLAUDE.md")
        self.move()
        self.write("AGENTS.md", f"{rules('agents')}\n{rules('claude')}".replace("claude three", "claude four"))
        self.assertEqual(self.approved_lines(), {"- claude one.", "- claude two."})
        self.assertEqual(self.status_by_section(), {"Rules": "new", "Rules (2)": "changed"})

    def test_a_text_without_a_heading_brings_its_approval_to_the_section_it_joins(self) -> None:
        for is_agents_approved, is_claude_approved in ((True, True), (True, False), (False, True), (False, False)):
            with self.subTest(is_agents_approved=is_agents_approved, is_claude_approved=is_claude_approved):
                self.write("CLAUDE.md", "@AGENTS.md\n\n- Never push.\n")
                self.write("AGENTS.md", f"Read this first.\n\n{TILL}")
                self.store.write({"files": {}, "comments": [], "glossary": {"approved": {}, "comments": []}})
                if is_agents_approved:
                    self.approve("AGENTS.md", "Till")
                if is_claude_approved:
                    self.approve("CLAUDE.md")
                self.move()
                self.assertEqual(self.approved_lines(), {*(["Count the coins at closing time."] if is_agents_approved else []),
                                                         *(["- Never push."] if is_claude_approved else [])})
                status = "approved" if is_agents_approved and is_claude_approved else "changed" if is_agents_approved else "new"
                self.assertEqual(self.status_by_section(), {"(top of the file)": "new", "Till": status})

    def test_each_comment_stays_with_its_text_under_a_repeated_title(self) -> None:
        self.write("CLAUDE.md", "## Frontend\n\n### Testing\n\nUse vitest.\n\n## Backend\n\n### Testing\n\nUse pytest.\n\n"
                                "### Testing\n\nUse a database.\n")
        self.write(".claude/CLAUDE.md", rules("folder"))
        self.write("AGENTS.md", rules("agents"))
        for path, key, text in (("CLAUDE.md", "Frontend › Testing", "vitest"), ("CLAUDE.md", "Backend › Testing (2)", "database"),
                                (".claude/CLAUDE.md", "Rules", "folder"), ("AGENTS.md", "Rules", "agents")):
            self.comment(path, key, text)
        self.move(".claude/CLAUDE.md")
        self.move()
        self.assertEqual(self.place_by_comment(), {
            "vitest": ("AGENTS.md", "Frontend › Testing"), "database": ("AGENTS.md", "Backend › Testing (2)"),
            "folder": ("AGENTS.md", "Rules (2)"), "agents": ("AGENTS.md", "Rules")})
        self.assertEqual(set(self.status_by_section().values()), {"new"})

    def test_a_comment_on_a_text_without_a_heading_finds_its_words(self) -> None:
        self.write("CLAUDE.md", "- Never push the coins.\n")
        self.write("AGENTS.md", TILL)
        self.comment("CLAUDE.md", "(top of the file)", "Why?", quote="the coins", nth=0)
        self.move()
        comment = self.store.read()["comments"][0]
        self.assertEqual((comment["path"], comment["key"], comment["nth"]), ("AGENTS.md", "Till", 1))

    def test_a_move_without_a_state_writes_none(self) -> None:
        self.write("CLAUDE.md", RETURNS)
        self.move()
        self.assertFalse((self.root / ".kulmine" / approvals.STORE).exists())
        self.assertEqual(set(self.status_by_section().values()), {"new"})

    def test_an_open_code_block_above_leaves_the_text_to_review(self) -> None:
        self.write("CLAUDE.md", RETURNS)
        self.write("AGENTS.md", "# Till\n\n```\ncount\n")
        self.approve("CLAUDE.md")
        self.move()
        self.assertNotIn("approved", self.status_by_section().values())


if __name__ == "__main__":
    unittest.main()
