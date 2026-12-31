"""The move of the old KB skills to `skills/`, in the Agent Skills format, and their life on the two sides of the knowledge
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
import kb_merge  # noqa: E402
import kb_version  # noqa: E402
import note_text  # noqa: E402
import kb_skills  # noqa: E402
from kb_sides import KBSides  # noqa: E402

LOGO_ID, WEBSITE_ID, FONTS_ID = "53hdy96cwnnz", "utzuhgjuhsdd", "vn5h24wrfqy5"
LOGO = (f'---\nsummary: "Steps of a logo."\naliases:\n  - "draw a mark"\n  - "logo, wordmark"\ntags: [brand, print]\nid: {LOGO_ID}\n'
        "---\nStart from the outline.\n\nTest it small.\n")
WEBSITE = (f"---\nsummary: Know-how on websites.\nid: {WEBSITE_ID}\n---\nSee [[meta-task/draw a logo|the logo]], [[draw a logo]] and "
           "[[Fonts]].\n\n| Phase | Note |\n| --- | --- |\n| Look | [[meta-task/draw a logo#Test]] |\n\n`[[draw a logo]]`\n")
FONTS = f"---\nid: {FONTS_ID}\n---\nFonts carry the tone of the brand. The guides are in `meta-task/`.\n"
LOGO_SKILL, WEBSITE_SKILL = "skills/draw-a-logo/SKILL.md", "skills/create-website/SKILL.md"


class KBWithSkills(test_ai_copy.KBWithGit):
    """A KB whose agent's side holds two KB skills, moved from their old folder: one the user wrote, one the agent wrote."""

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
        self.move_summary = kb_skills.move_old_notes(self.kb)

    def text(self, note: str) -> str:
        return (self.copy / note).read_text()


class KbSkills(KBWithSkills):
    def test_each_old_note_becomes_a_skill_in_one_commit(self) -> None:
        self.assertEqual({note["was"]: note["path"] for note in self.move_summary["kb_skills"]},
                         {"meta-task/draw a logo.md": LOGO_SKILL, "meta-task/create website.md": WEBSITE_SKILL})
        self.assertFalse((self.copy / "meta-task").exists())
        self.assertEqual(run_git(self.copy, "status", "--porcelain"), "")
        self.assertEqual(run_git(self.copy, "log", "-1", "--format=%s").strip(), kb_skills.SUBJECT)
        self.assertEqual(self.text(LOGO_SKILL), '---\nname: draw-a-logo\ndescription: "Use when asked to: draw a logo."\nmetadata:\n'
                         '  author: "user"\n  aliases: "draw a mark, logo wordmark"\n  id: "53hdy96cwnnz"\n  tags: "brand, print"\n---\n'
                         "Start from the outline.\n\nTest it small.\n")
        self.assertNotIn("author", self.text(WEBSITE_SKILL))
        self.assertEqual(kb_skills.move_old_notes(self.kb)["commit"], "")

    def test_the_links_reach_the_moved_notes_under_their_old_names(self) -> None:
        link = "[[skills/draw-a-logo/SKILL"
        self.assertIn(f"See {link}|the logo]], {link}|draw a logo]] and [[Fonts]].", self.text(WEBSITE_SKILL))
        self.assertIn(f"| Look | {link}#Test\\|draw a logo > Test]] |", self.text(WEBSITE_SKILL))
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


class SkillsOnTheScreen(KBWithSkills):
    """The changes the user makes to a KB skill on the KB screen."""

    def setUp(self) -> None:
        super().setUp()
        self.sides = KBSides(self.kb)

    def files(self, root: Path) -> set[str]:
        return {path.relative_to(root).as_posix() for path in (root / "skills").rglob("*")}

    def rename(self, name: str, side: str = "ai", key: str = LOGO_ID) -> str:
        return self.sides.place(key, side, name=name)["label"]

    def test_a_rename_gives_the_folder_the_name_and_the_links_a_new_name(self) -> None:
        before = {path: self.text(path) for path in (LOGO_SKILL, WEBSITE_SKILL)}
        self.assertEqual(self.rename("Sketch a Mark!"), "Renamed draw-a-logo to sketch-a-mark, updated the links in 1 note")
        self.assertEqual(self.files(self.copy), {"skills/sketch-a-mark", "skills/sketch-a-mark/SKILL.md", "skills/create-website", WEBSITE_SKILL})
        skill_text = self.text("skills/sketch-a-mark/SKILL.md")
        self.assertTrue(skill_text.startswith('---\nname: sketch-a-mark\ndescription: "Use when asked to: sketch a mark."\n'), skill_text)
        self.assertEqual(note_text.id_of("skills/sketch-a-mark/SKILL.md", skill_text), LOGO_ID)
        link = "[[skills/sketch-a-mark/SKILL"
        self.assertIn(f"See {link}|the logo]], {link}|sketch a mark]] and [[Fonts]].", self.text(WEBSITE_SKILL))
        self.assertIn(f"{link}#Test\\|sketch a mark > Test]]", self.text(WEBSITE_SKILL))
        self.assertEqual(run_git(self.copy, "status", "--porcelain"), "")
        self.assertEqual(self.sides.undo()["label"], "Renamed draw-a-logo to sketch-a-mark, updated the links in 1 note")
        self.assertEqual({path: self.text(path) for path in before}, before)
        self.assertEqual(self.files(self.copy), {"skills/draw-a-logo", LOGO_SKILL, "skills/create-website", WEBSITE_SKILL})
        self.sides.redo()
        self.assertIn("name: sketch-a-mark\n", self.text("skills/sketch-a-mark/SKILL.md"))

    def test_a_renamed_skill_with_a_second_id_on_one_side_stays_one_note(self) -> None:
        self.sides.copy([LOGO_ID], "ai")
        self.rename("Sketch a mark")
        file = self.kb / LOGO_SKILL
        file.write_text(file.read_text().replace("---\n", f"---\nid: {FONTS_ID}\n", 1))
        pair = self.sides.comparison().pair_by_key[LOGO_ID]
        self.assertEqual((pair.mine, pair.ai), (LOGO_SKILL, "skills/sketch-a-mark/SKILL.md"))

    def test_a_name_the_format_or_another_skill_refuses_changes_nothing(self) -> None:
        self.assertEqual(self.rename("Draw a LOGO"), "")
        for name, reason in (("create website", "create-website already exists in skills."), ("!!!", "letters or numbers")):
            with self.assertRaisesRegex(kb.Invalid, reason):
                self.rename(name)
        self.assertTrue((self.copy / LOGO_SKILL).is_file())

    def test_a_skill_stays_among_the_others(self) -> None:
        for key in (LOGO_ID, "folder:skills/draw-a-logo", "folder:skills"):
            with self.assertRaisesRegex(kb.Invalid, "only in skills"):
                self.sides.place(key, "ai", folder="Brand")
        with self.assertRaisesRegex(kb.Invalid, "only in skills"):
            self.sides.place("folder:skills", "ai", name="abilities")
        self.assertEqual(self.sides.place(LOGO_ID, "ai", folder="skills")["label"], "")
        self.assertEqual(self.sides.place("folder:skills/draw-a-logo", "ai", name="sketch")["label"],
                         "Renamed draw-a-logo to sketch, updated the links in 1 note")

    def test_a_deleted_skill_takes_its_folder_along_and_comes_back_whole(self) -> None:
        self.ai_commit(self.copy, "skills/draw-a-logo/references/grids.md", "Grids.", "Add the grids")
        self.assertEqual(self.sides.delete(LOGO_ID, "ai")["label"], "Deleted draw-a-logo from AI KB with the 1 other file of its folder")
        self.assertEqual(self.files(self.copy), {"skills/create-website", WEBSITE_SKILL})
        self.sides.undo()
        self.assertEqual((self.copy / "skills/draw-a-logo/references/grids.md").read_text(), "Grids.")
        self.assertEqual(self.sides.delete(WEBSITE_ID, "ai")["label"], "Deleted create-website from AI KB")

    def test_the_other_files_of_a_skill_are_copied_and_deleted_with_it(self) -> None:
        folder = "skills/create-website"
        for file, content in (("build.py", "print()"), ("references/list.md", "One."), ("grid.png", "picture")):
            self.ai_commit(self.copy, f"{folder}/{file}", content, f"Add {file}")
        self.ai_commit(self.copy, WEBSITE_SKILL, self.text(WEBSITE_SKILL) + "![[grid.png]]\n", "Show the grid")
        skill_files = {path for path in self.files(self.copy) if path.startswith(folder)}
        self.assertEqual(self.sides.copy([WEBSITE_ID], "ai")["label"], "Added create-website to My KB with the 3 other files of its folder")
        self.assertEqual(self.files(self.kb), skill_files)
        self.sides.undo()
        self.assertFalse((self.kb / folder).exists())
        every_key = [pair.key for pair in self.sides.comparison().pair_by_key.values() if (pair.ai or "").startswith(folder)]
        self.sides.copy(every_key, "ai")
        self.assertEqual(self.files(self.kb), skill_files)
        self.sides.delete(WEBSITE_ID, "ai")
        self.assertEqual(self.sides.copy([WEBSITE_ID], "ai")["label"], "Deleted create-website from My KB with the 3 other files of its folder")
        self.assertFalse((self.kb / folder).exists())
        self.sides.undo()
        self.assertEqual(self.files(self.kb), skill_files)
        (self.kb / folder / "build.py").unlink()
        self.sides.copy([WEBSITE_ID], "mine")
        self.assertEqual(self.files(self.copy) - {"skills/draw-a-logo", LOGO_SKILL}, skill_files - {f"{folder}/build.py"})

    def test_a_note_put_beside_the_skills_is_one(self) -> None:
        self.assertEqual(self.sides.place(FONTS_ID, "ai", folder="skills")["label"],
                         "Made Fonts the KB skill fonts, updated the links in 1 note")
        self.assertIn('name: fonts\ndescription: "Use when asked to: Fonts."\nmetadata:\n  author: "user"', self.text("skills/fonts/SKILL.md"))
        self.sides.undo()
        self.assertEqual((self.text("Brand/Fonts.md"), (self.copy / "skills/fonts").exists()), (FONTS, False))
        answer = self.sides.create("ai", "skills")
        self.assertEqual(answer["label"], "Created untitled in skills")
        self.rename("Sell", key=answer["note"])
        self.assertIn('name: sell\ndescription: "Use when asked to: sell."', self.text("skills/sell/SKILL.md"))
        # The user's KB has no skill yet: a folder of that name is theirs.
        self.sides.create("mine", "skills", "Violin")
        self.assertTrue((self.kb / "skills/Violin.md").is_file())

    def test_the_screen_names_a_skill_by_its_name(self) -> None:
        kb_state = self.sides.state()
        self.assertIn("skills", kb_state["folders"]["ai"])
        self.assertNotIn("skills/draw-a-logo", kb_state["folders"]["ai"])
        self.assertEqual([match["key"] for match in self.sides.search("create-w") if match["by"] == "name"], [WEBSITE_ID])
        self.assertEqual([match for match in self.sides.search("skill") if match["by"] == "name"], [])
        self.assertEqual(kb.breadcrumb(self.copy, LOGO_SKILL), ["skills", "draw-a-logo"])

    def test_the_place_of_the_other_side_is_copied_in_the_form_it_asks(self) -> None:
        self.assertEqual(set(self.sides.comparison().kinds_by_key[LOGO_ID]) & {"name", "folder"}, {"name", "folder"})
        for parts, path in ((["name"], "Brand/draw-a-logo.md"), (["folder"], "skills/logo-steps/SKILL.md"), (["name", "folder"], LOGO_SKILL)):
            with self.subTest(parts):
                self.sides.copy([LOGO_ID], "ai", parts)
                text = (self.kb / path).read_text()
                self.assertEqual(text.startswith("---\nname: "), kb.is_skill_file(path), text)
                self.assertEqual(note_text.id_of(path, text), LOGO_ID)
                self.sides.undo()
                self.assertEqual((self.kb / "Brand/Logo steps.md").read_text(), LOGO)
                self.assertFalse((self.kb / "skills").exists() and any((self.kb / "skills").iterdir()))
        self.sides.copy([LOGO_ID], "ai")
        self.assertEqual(self.sides.comparison().kinds_by_key[LOGO_ID], ())
        self.sides.undo()
        self.sides.copy([LOGO_ID], "mine")
        self.assertEqual(self.sides.comparison().kinds_by_key[LOGO_ID], ())
        self.assertFalse((self.copy / "skills/draw-a-logo").exists())

    def test_a_renamed_skill_is_one_renamed_note_and_the_users_name_reaches_the_agent(self) -> None:
        self.sides.copy_all()
        self.sides.sync()
        self.rename("sketch", "mine")
        comparison = self.sides.comparison()
        self.assertEqual({key: kinds for key, kinds in comparison.kinds_by_key.items() if kinds}, {LOGO_ID: ("name", "index")})
        self.assertEqual(comparison.author(LOGO_ID, "name"), "mine")
        self.sides.copy([LOGO_ID], "ai")
        self.assertTrue((self.kb / LOGO_SKILL).is_file())
        self.sides.undo()
        self.ai_commit(self.copy, LOGO_SKILL, self.text(LOGO_SKILL).replace("small", "at 16 pixels"), "Test the size")
        self.sides.sync()
        self.assertEqual(self.files(self.copy), {"skills/sketch", "skills/sketch/SKILL.md", "skills/create-website", WEBSITE_SKILL})
        text = self.text("skills/sketch/SKILL.md")
        self.assertIn("name: sketch\n", text)
        self.assertIn("at 16 pixels", text)
        self.assertIn("[[skills/sketch/SKILL|sketch]]", self.text(WEBSITE_SKILL))


    def test_a_renamed_skill_with_other_files_is_one_difference_and_moves_whole(self) -> None:
        folder, new_folder = "skills/create-website", "skills/build-website"
        for file in ("build.py", "references/list.md"):
            self.ai_commit(self.copy, f"{folder}/{file}", f"Text of {file}", f"Add {file}")
        self.sides.copy_all()
        self.sides.sync()
        self.rename("build website", key=WEBSITE_ID)
        moved_files = {path.replace(folder, new_folder) for path in self.files(self.kb) if path.startswith(folder)}
        comparison = self.sides.comparison()
        self.assertEqual({key: kinds for key, kinds in comparison.kinds_by_key.items() if kinds}, {WEBSITE_ID: ("name", "index")})
        for source, root, expected_files in (("ai", self.kb, moved_files),
                                             ("mine", self.copy, {path.replace(new_folder, folder) for path in moved_files})):
            self.sides.copy([WEBSITE_ID], source, ["name"])
            self.assertEqual({path for path in self.files(root) if "website" in path}, expected_files)
            self.sides.undo()
        # A file the user adds under the old name follows the skill.
        (self.kb / folder / "own.txt").write_text("Mine.")
        self.sides.sync()
        self.assertEqual((self.copy / new_folder / "own.txt").read_text(), "Mine.")
        self.sides.copy_all()
        self.assertEqual({path for path in self.files(self.kb) if "website" in path}, {*moved_files, f"{new_folder}/own.txt"})

    def test_the_links_to_an_ignored_rename_keep_reaching_the_users_note(self) -> None:
        self.sides.copy_all()
        index = "See [[skills/create-website/SKILL|create-website]] and [[Fonts]].\n"
        (self.kb / "Index.md").write_text(index)
        self.sides.sync()
        self.rename("build website", key=WEBSITE_ID)
        self.rename("Typefaces", key=FONTS_ID)
        self.assertIn("[[skills/build-website/SKILL|build-website]] and [[Typefaces]]", self.text("Index.md"))
        self.ai_commit(self.copy, "Finance/Quant/Sharpe ratio.md", "Return over risk.", "Edit another note")
        self.sides.leave([WEBSITE_ID, FONTS_ID])
        self.sides.copy_all()
        index_text = (self.kb / "Index.md").read_text()
        self.assertIn(index.strip(), index_text)
        self.assertEqual((self.kb / "Finance/Quant/Sharpe ratio.md").read_text().endswith("Return over risk."), True)
        self.assertTrue((self.kb / WEBSITE_SKILL).is_file() and (self.kb / "Brand/Fonts.md").is_file())

    def test_a_link_the_agent_left_with_the_old_name_follows_the_rename_into_my_kb(self) -> None:
        self.sides.copy_all()
        (self.kb / "Index.md").write_text("See [[skills/create-website/SKILL|create-website]], [[Fonts]] and [[Nothing]].\n")
        self.sides.sync()
        run_git(self.copy, "mv", "skills/create-website", "skills/build-website")
        run_git(self.copy, "mv", "Brand/Fonts.md", "Brand/Typefaces.md")
        skill_text = self.text("skills/build-website/SKILL.md").replace("name: create-website", "name: build-website")
        self.ai_commit(self.copy, "skills/build-website/SKILL.md", skill_text, "Rename two notes")
        self.ai_commit(self.copy, "Index.md", self.text("Index.md") + "A new line.\n", "Add a line")
        self.assertIn("create-website", self.text("Index.md"))
        # The user takes the renames one by one, then the rest.
        for key in (WEBSITE_ID, FONTS_ID):
            self.sides.copy([key], "ai")
        self.sides.copy_all()
        links = "See [[skills/build-website/SKILL|build-website]], [[Typefaces]] and [[Nothing]].\nA new line.\n"
        self.assertTrue((self.kb / "Index.md").read_text().endswith(links))
        for _ in range(3):
            self.sides.undo()
        self.ai_commit(self.copy, "Index.md", self.text("Index.md").replace(links, "See [[skills/create-website/SKILL|create-website]], "
                       "[[Fonts]] and [[Nothing]].\nA new line.\n"), "Go back to the old links")
        [index_key] = [pair.key for pair in self.sides.comparison().pair_by_key.values() if pair.mine == "Index.md"]
        self.sides.leave([index_key])
        self.sides.copy_all()
        self.assertNotIn("A new line.", (self.kb / "Index.md").read_text())
        self.assertIn("skills/build-website", self.text("Index.md"))
        self.assertTrue(next(entry for entry in self.sides.state()["entries"] if entry["key"] == index_key).get("left"))
        self.sides.stop_leaving([index_key])
        self.sides.copy_all()
        self.assertEqual((self.kb / "Index.md").read_text(), self.text("Index.md"))
        self.assertEqual({key: kinds for key, kinds in self.sides.comparison().kinds_by_key.items() if kinds}, {})
        self.assertIn("See [[skills/build-website/SKILL|build-website]], [[Typefaces]] and [[Nothing]].", (self.kb / "Index.md").read_text())
        for _ in ("copy all", "stop ignoring", "copy all"):
            self.sides.undo()
        self.assertIn("See [[skills/create-website/SKILL|create-website]], [[Fonts]] and [[Nothing]].", (self.kb / "Index.md").read_text())

    def test_files_with_one_name_in_two_skills_stay_with_their_own_skill(self) -> None:
        """The agent deletes one skill and adds another, and both have a `build.py`."""
        for has_ids in (True, False):
            with self.subTest(has_ids=has_ids):
                sides = self.sides_with_two_skills(has_ids)
                mine, ai = sides.root_by_side["mine"], sides.root_by_side["ai"]
                self.assertEqual(sides.comparison().move_by_key, {})
                key_by_name = {(pair.mine or pair.ai).split("/")[1]: pair.key for pair in sides.comparison().pair_by_key.values()
                               if kb.is_skill_file(pair.mine or pair.ai or "")}
                for name, root in (("write-emails", mine), ("make-sites", ai)):
                    source_root = ai if root == mine else mine
                    skill_files = {path for path in self.files(source_root) if path.startswith(f"skills/{name}")}
                    files_before = self.files(root)
                    label = sides.copy([key_by_name[name]], "ai" if root == mine else "mine")["label"]
                    self.assertIn("with the 1 other file of its folder", label)
                    self.assertEqual(self.files(root), files_before | skill_files)
                    sides.undo()
                    self.assertEqual(self.files(root), files_before)
                self.assertIn("with the 1 other file", sides.copy([key_by_name["make-sites"]], "ai")["label"])
                self.assertEqual(self.files(mine), set())

    def sides_with_two_skills(self, has_ids: bool) -> KBSides:
        kb_folder = self.kb.parent / f"Skills {has_ids}"
        run_git(self.kb.parent, "init", "-q", "-b", "main", str(kb_folder))

        def write_skill(root: Path, name: str, note_id: str, script: str) -> None:
            folder = root / "skills" / name
            folder.mkdir(parents=True)
            metadata = f"metadata:\n  id: {note_id}\n" if has_ids else ""
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Use when asked to {name}.\n{metadata}---\nRun {script}.\n")
            (folder / "build.py").write_text(script)
            run_git(root, "add", "-A")
            run_git(root, "commit", "-q", "-m", f"Learn to {name}")

        write_skill(kb_folder, "make-sites", LOGO_ID, "make()")
        copy = Path(ai_copy.open_copy(kb_folder)["copy"])
        run_git(copy, "rm", "-r", "-q", "skills/make-sites")
        write_skill(copy, "write-emails", WEBSITE_ID, "send()")
        return KBSides(kb_folder)


class SkillNames(unittest.TestCase):
    def test_a_name_fits_the_format(self) -> None:
        for name, skill_name in (("progettare UI", "progettare-ui"), ("Attività & C++", "attivita-c"), ("a_b -- c", "a-b-c"),
                                 ("word " * 30, ("word-" * 30)[:64].rstrip("-"))):
            self.assertEqual(note_text.skill_name(name), skill_name)

    def test_two_notes_of_one_name_and_a_taken_name_stay_apart(self) -> None:
        files = ["meta-task/plan.md", "meta-task/web/plan.md", "meta-task/Sell.md", "meta-task/!!.md", "skills/sell/SKILL.md"]
        version = kb_version.Version({path: kb_version.File("100644", path) for path in files}, lambda _: {})
        self.assertEqual(kb_skills.new_paths(version), {"meta-task/plan.md": "skills/plan/SKILL.md",
                                                          "meta-task/web/plan.md": "skills/web-plan/SKILL.md"})


    def test_a_number_after_a_taken_name_goes_to_the_folder(self) -> None:
        self.assertEqual(kb_merge.numbered(WEBSITE_SKILL, 2), "skills/create-website-2/SKILL.md")


class SkillText(unittest.TestCase):
    TEXT = ("---\nname: draw-a-logo\ndescription: Use when drawing a logo.\nlicense: MIT\nmetadata:\n"
            f'  aliases: "draw a mark, wordmark"\n  id: {LOGO_ID}\n---\nBody.\n')

    def parts(self, text: str) -> dict[str, object]:
        return {part: note_text.part_of(LOGO_SKILL, text, part) for part in note_text.PARTS}

    def test_the_parts_of_a_skill_sit_in_the_fields_of_the_format(self) -> None:
        self.assertEqual(self.parts(self.TEXT), {"summary": "Use when drawing a logo.", "aliases": ["draw a mark", "wordmark"],
                                                 "properties": "license: MIT", "body": "Body.\n"})
        self.assertEqual(note_text.id_of(LOGO_SKILL, self.TEXT), LOGO_ID)
        self.assertEqual(note_text.id_of("Brand/Logo.md", self.TEXT), "")

    def test_a_changed_part_leaves_the_others_as_they_were(self) -> None:
        for part, content in (("summary", "Use when a brand needs a mark."), ("aliases", ["a mark", "a sign"]), ("aliases", []),
                              ("properties", "license: Apache-2.0"), ("body", "Text.\n")):
            with self.subTest(part):
                changed_text = note_text.with_part(LOGO_SKILL, self.TEXT, part, content)
                self.assertEqual(self.parts(changed_text), {**self.parts(self.TEXT), part: content})
                self.assertEqual(note_text.id_of(LOGO_SKILL, changed_text), LOGO_ID)
                self.assertTrue(changed_text.startswith("---\nname: draw-a-logo\n"))
        self.assertNotIn("other", note_text.with_part(LOGO_SKILL, self.TEXT, "properties", "name: other\nlicense: MIT"))

    def test_a_note_takes_the_form_of_its_new_place_and_back(self) -> None:
        skill_text = note_text.fitted(LOGO_SKILL, LOGO, "Brand/Logo steps.md")
        self.assertIn('name: draw-a-logo\ndescription: "Use when asked to: Logo steps."', skill_text)
        renamed_text = note_text.fitted("skills/sketch/SKILL.md", skill_text, LOGO_SKILL)
        self.assertTrue(renamed_text.startswith("---\nname: sketch\n"))
        plain_text = note_text.fitted("Brand/Logo.md", self.TEXT, LOGO_SKILL)
        self.assertEqual(plain_text, f'---\nid: {LOGO_ID}\nsummary: "Use when drawing a logo."\naliases:\n  - "draw a mark"\n  - "wordmark"\n'
                                     "license: MIT\n---\nBody.\n")
        self.assertEqual(note_text.fitted("Brand/Mark.md", plain_text, "Brand/Logo.md"), plain_text)

    def test_a_link_shows_the_name_of_the_skill_it_reaches(self) -> None:
        def relinked(text: str, new_target: str) -> str:
            return note_text.rewritten_links(text, lambda _: new_target)

        for old_link, new_link in (("[[Logo steps]]", "[[skills/b-c/SKILL|Logo steps]]"), ("[[Logo|the mark]]", "[[skills/b-c/SKILL|the mark]]"),
                                   ("[[skills/a/SKILL|a]]", "[[skills/b-c/SKILL|b c]]"), ("[[skills/a/SKILL|its steps]]", "[[skills/b-c/SKILL|its steps]]"),
                                   ("| [[skills/a/SKILL#X\\|a > X]] |", "| [[skills/b-c/SKILL#X\\|b c > X]] |"), ("![[Logo]]", "![[skills/b-c/SKILL]]"),
                                   ("[[skills/a-d/SKILL|a-d]]", "[[skills/b-c/SKILL|b-c]]"),
                                   ("| `x` [[Logo]] |","| `x` [[skills/b-c/SKILL\\|Logo]] |")):
            self.assertEqual(relinked(old_link, "skills/b-c/SKILL"), new_link)
        self.assertEqual(relinked("| [[skills/a/SKILL\\|a]] |", "Brand/Logo"), "| [[Brand/Logo]] |")
        self.assertEqual(note_text.with_shown_names("See [[skills/b-c/SKILL]]."), "See b-c.")

    def test_an_id_stays_in_the_metadata(self) -> None:
        self.assertEqual(note_text.with_id(LOGO_SKILL, self.TEXT, FONTS_ID), self.TEXT.replace(LOGO_ID, f'"{FONTS_ID}"'))
        without_metadata = "---\nname: draw-a-logo\ndescription: Use when drawing a logo.\n---\nBody.\n"
        self.assertEqual(note_text.with_id(LOGO_SKILL, without_metadata, FONTS_ID),
                         without_metadata.replace("logo.\n---", f'logo.\nmetadata:\n  id: "{FONTS_ID}"\n---'))

    def test_the_id_in_the_metadata_wins_over_a_field(self) -> None:
        text = self.TEXT.replace("---\n", f"---\nid: {FONTS_ID}\n", 1)
        self.assertEqual(note_text.ids_of(LOGO_SKILL, text), [LOGO_ID, FONTS_ID])
        self.assertEqual(note_text.id_of(LOGO_SKILL, text), LOGO_ID)
        self.assertEqual(note_text.with_id(LOGO_SKILL, text, LOGO_ID), self.TEXT.replace(LOGO_ID, f'"{LOGO_ID}"'))
        self.assertEqual(note_text.id_of("Brand/Logo.md", note_text.fitted("Brand/Logo.md", text, LOGO_SKILL)), LOGO_ID)
        # A skill whose only id is the field keeps it.
        self.assertEqual(note_text.id_of(LOGO_SKILL, text.replace(f"  id: {LOGO_ID}\n", "")), FONTS_ID)

    def test_a_folded_description_and_a_clippers_description_are_read_apart(self) -> None:
        self.assertEqual(kb.frontmatter("---\nname: a\ndescription: >-\n  Use when\n  drawing.\n---\n")["summary"], "Use when drawing.")
        self.assertNotIn("summary", kb.frontmatter("---\ntitle: A page\ndescription: Clipped.\n---\n"))


if __name__ == "__main__":
    unittest.main()
