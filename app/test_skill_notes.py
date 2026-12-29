"""The move of the old skill notes to `skills/`, in the Agent Skills format, and their life on the two sides of the knowledge
base (KB) after it. Run with `python3 -m unittest`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ai_copy  # noqa: E402
from test_ai_copy import run_git  # noqa: E402

import ai_copy  # noqa: E402
import kb  # noqa: E402
import kb_version  # noqa: E402
import note_text  # noqa: E402
import skill_notes  # noqa: E402
from kb_sides import KBSides  # noqa: E402

LOGO_ID, WEBSITE_ID, FONTS_ID = "53hdy96cwnnz", "utzuhgjuhsdd", "vn5h24wrfqy5"
LOGO = (f'---\nsummary: "Steps of a logo."\naliases:\n  - "draw a mark"\n  - "logo, wordmark"\ntags: [brand, print]\nid: {LOGO_ID}\n'
        "---\nStart from the outline.\n\nTest it small.\n")
WEBSITE = (f"---\nsummary: Know-how on websites.\nid: {WEBSITE_ID}\n---\nSee [[meta-task/draw a logo|the logo]], [[draw a logo]] and "
           "[[Fonts]].\n\n| Phase | Note |\n| --- | --- |\n| Look | [[meta-task/draw a logo#Test]] |\n\n`[[draw a logo]]`\n")
FONTS = f"---\nid: {FONTS_ID}\n---\nFonts carry the tone of the brand. The guides are in `meta-task/`.\n"
LOGO_SKILL, WEBSITE_SKILL = "skills/draw-a-logo/SKILL.md", "skills/create-website/SKILL.md"


class SkillNotes(test_ai_copy.KBWithGit):
    def setUp(self) -> None:
        super().setUp()
        (self.kb / "Brand").mkdir()
        (self.kb / "Brand" / "Logo steps.md").write_text(LOGO)
        (self.kb / "Brand" / "Fonts.md").write_text(FONTS)
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "Brand")
        self.copy = Path(ai_copy.open_copy(self.kb)["copy"])
        (self.copy / "meta-task").mkdir()
        run_git(self.copy, "mv", "Brand/Logo steps.md", "meta-task/draw a logo.md")
        self.ai_commit(self.copy, "meta-task/create website.md", WEBSITE, "Learn websites")
        self.move_summary = skill_notes.move_old_notes(self.kb)

    def text(self, note: str) -> str:
        return (self.copy / note).read_text()

    def test_each_old_note_becomes_a_skill_in_one_commit(self) -> None:
        self.assertEqual({note["was"]: note["path"] for note in self.move_summary["skill_notes"]},
                         {"meta-task/draw a logo.md": LOGO_SKILL, "meta-task/create website.md": WEBSITE_SKILL})
        self.assertFalse((self.copy / "meta-task").exists())
        self.assertEqual(run_git(self.copy, "status", "--porcelain"), "")
        self.assertEqual(run_git(self.copy, "log", "-1", "--format=%s").strip(), skill_notes.SUBJECT)
        self.assertEqual(self.text(LOGO_SKILL), '---\nname: draw-a-logo\ndescription: "Use when asked to: draw a logo."\nmetadata:\n'
                         '  author: "user"\n  aliases: "draw a mark, logo wordmark"\n  id: "53hdy96cwnnz"\n  tags: "brand, print"\n---\n'
                         "Start from the outline.\n\nTest it small.\n")
        self.assertNotIn("author", self.text(WEBSITE_SKILL))
        self.assertEqual(skill_notes.move_old_notes(self.kb)["commit"], "")

    def test_the_links_reach_the_moved_notes_under_their_old_names(self) -> None:
        link = "[[skills/draw-a-logo/SKILL"
        self.assertIn(f"See {link}|the logo]], {link}|draw a logo]] and [[Fonts]].", self.text(WEBSITE_SKILL))
        self.assertIn(f"| Look | {link}#Test\\|draw a logo]] |", self.text(WEBSITE_SKILL))
        self.assertIn("`[[draw a logo]]`", self.text(WEBSITE_SKILL))
        self.assertEqual(self.move_summary["mention"], ["Brand/Fonts.md"])
        self.assertEqual([target for target in kb.lint(self.copy)["unresolved"] if "logo" in target], [])

    def test_the_users_edits_reach_the_skill_that_came_from_their_note(self) -> None:
        note = self.kb / "Brand" / "Logo steps.md"
        note.write_text(LOGO.replace("Test it small.", "Test it at 16 pixels.").replace("Steps of a logo.", "My steps."))
        ai_copy.open_copy(self.kb)
        self.assertIn("Test it at 16 pixels.", self.text(LOGO_SKILL))
        self.assertIn('description: "Use when asked to: draw a logo."', self.text(LOGO_SKILL))
        self.assertNotIn("My steps", self.text(LOGO_SKILL))
        self.assertFalse((self.copy / "Brand" / "Logo steps.md").exists())

    def test_the_user_takes_the_skills_into_their_kb(self) -> None:
        sides = KBSides(self.kb)
        self.assertEqual(sides.comparison().move_by_key, {})
        sides.copy_all()
        self.assertEqual((self.kb / LOGO_SKILL).read_text(), self.text(LOGO_SKILL))
        self.assertFalse((self.kb / "Brand" / "Logo steps.md").exists())
        self.assertEqual((self.kb / WEBSITE_SKILL).read_text(), self.text(WEBSITE_SKILL))


class SkillNames(unittest.TestCase):
    def test_a_name_fits_the_format(self) -> None:
        for name, skill_name in (("progettare UI", "progettare-ui"), ("Attività & C++", "attivita-c"), ("a_b -- c", "a-b-c"),
                                 ("word " * 30, ("word-" * 30)[:64].rstrip("-"))):
            self.assertEqual(note_text.skill_name(name), skill_name)

    def test_two_notes_of_one_name_and_a_taken_name_stay_apart(self) -> None:
        files = ["meta-task/plan.md", "meta-task/web/plan.md", "meta-task/Sell.md", "meta-task/!!.md", "skills/sell/SKILL.md"]
        version = kb_version.Version({path: kb_version.File("100644", path) for path in files}, lambda _: {})
        self.assertEqual(skill_notes.new_paths(version), {"meta-task/plan.md": "skills/plan/SKILL.md",
                                                          "meta-task/web/plan.md": "skills/web-plan/SKILL.md"})


class SkillText(unittest.TestCase):
    TEXT = ("---\nname: draw-a-logo\ndescription: Use when drawing a logo.\nlicense: MIT\nmetadata:\n"
            f'  aliases: "draw a mark, wordmark"\n  id: {LOGO_ID}\n---\nBody.\n')

    def parts(self, text: str) -> dict[str, object]:
        return {part: note_text.part_of(LOGO_SKILL, text, part) for part in note_text.PARTS}

    def test_the_parts_of_a_skill_sit_in_the_fields_of_the_format(self) -> None:
        self.assertEqual(self.parts(self.TEXT), {"summary": "Use when drawing a logo.", "aliases": ["draw a mark", "wordmark"],
                                                 "properties": "name: draw-a-logo\nlicense: MIT", "body": "Body.\n"})
        self.assertEqual(note_text.id_of(LOGO_SKILL, self.TEXT), LOGO_ID)
        self.assertEqual(note_text.id_of("Brand/Logo.md", self.TEXT), "")

    def test_a_changed_part_leaves_the_others_as_they_were(self) -> None:
        for part, content in (("summary", "Use when a brand needs a mark."), ("aliases", ["a mark", "a sign"]), ("aliases", []),
                              ("properties", "name: draw-a-logo\nlicense: Apache-2.0"), ("body", "Text.\n")):
            with self.subTest(part):
                changed_text = note_text.with_part(LOGO_SKILL, self.TEXT, part, content)
                self.assertEqual(self.parts(changed_text), {**self.parts(self.TEXT), part: content})
                self.assertEqual(note_text.id_of(LOGO_SKILL, changed_text), LOGO_ID)
                self.assertTrue(changed_text.startswith("---\nname: draw-a-logo\n"))

    def test_an_id_stays_in_the_metadata(self) -> None:
        self.assertEqual(note_text.with_id(LOGO_SKILL, self.TEXT, FONTS_ID), self.TEXT.replace(LOGO_ID, f'"{FONTS_ID}"'))
        without_metadata = "---\nname: draw-a-logo\ndescription: Use when drawing a logo.\n---\nBody.\n"
        self.assertEqual(note_text.with_id(LOGO_SKILL, without_metadata, FONTS_ID),
                         without_metadata.replace("logo.\n---", f'logo.\nmetadata:\n  id: "{FONTS_ID}"\n---'))

    def test_a_folded_description_and_a_clippers_description_are_read_apart(self) -> None:
        self.assertEqual(kb.frontmatter("---\nname: a\ndescription: >-\n  Use when\n  drawing.\n---\n")["summary"], "Use when drawing.")
        self.assertNotIn("summary", kb.frontmatter("---\ntitle: A page\ndescription: Clipped.\n---\n"))


if __name__ == "__main__":
    unittest.main()
