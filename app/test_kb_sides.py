"""The knowledge base (KB) screen's comparison and changes, on both sides. Run with `python3 -m unittest`."""

from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_copy  # noqa: E402
import kb  # noqa: E402
import kb_history  # noqa: E402
import kb_ids  # noqa: E402
import note_text  # noqa: E402
import page_data  # noqa: E402
from kb_sides import AI, MINE, KBSides  # noqa: E402
from kb_version import name_of  # noqa: E402
from test_ai_copy import KBWithGit, run_git  # noqa: E402

SHARPE = "Finance/Quant/Sharpe ratio.md"
KELLY = "Finance/Quant/Kelly.md"
VOLATILITY = "Finance/Volatility.md"
PIXEL = base64.b64encode(b"\x89PNG\r\n\x1a\n\xff\x00 not a real picture").decode()


class TwoSides(KBWithGit):
    """Three linked notes with ids, the same on both sides."""

    def setUp(self) -> None:
        super().setUp()
        (self.kb / VOLATILITY).write_text("Spread of returns, the risk in [[Sharpe ratio]].")
        (self.kb / KELLY).write_text("---\nsummary: Bet sizing.\n---\nFrom the edge.\n\nAnd the odds, see [[Volatility]].")
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "More notes")
        kb_ids.give_ids(self.kb)
        self.agent_kb = ai_copy.copy_path(self.kb)
        self.sides = KBSides(self.kb)

    def key(self, path: str, side: str = MINE) -> str:
        return self.sides.comparison().key_by_path_by_side[side][path]

    def body(self, folder: Path, path: str) -> str:
        return str(note_text.part_of(path, (folder / path).read_text(), "body"))

    @staticmethod
    def files_of(folder: Path) -> dict[str, bytes]:
        return {str(file.relative_to(folder)): file.read_bytes() for file in folder.rglob("*")
                if file.is_file() and not str(file.relative_to(folder)).startswith((".git", ".kulmine"))}

    def rewrite(self, folder: Path, path: str, old: str, new: str) -> None:
        file = folder / path
        self.assertIn(old, file.read_text())
        file.write_text(file.read_text().replace(old, new))
        if folder == self.agent_kb:
            self.commit_agent()

    def commit_agent(self) -> None:
        run_git(self.agent_kb, "add", "-A")
        run_git(self.agent_kb, "commit", "-q", "-m", "The agent's work")

    def move_on_agent_side(self, source: str, destination: str) -> None:
        (self.agent_kb / destination).parent.mkdir(parents=True, exist_ok=True)
        run_git(self.agent_kb, "mv", source, destination)
        self.commit_agent()

    def differences(self) -> dict[str, dict[str, str]]:
        """The kinds and authors of each difference, by the file's name in the user's KB or in the agent's."""
        return {entry["mine"] or entry["ai"]: entry["kinds"] for entry in self.sides.state()["entries"]
                if entry.get("kinds") and not entry.get("left")}


class Comparing(TwoSides):
    def test_two_equal_sides_have_no_difference(self) -> None:
        self.assertEqual(self.differences(), {})
        kb_state = self.sides.state()
        self.assertTrue(kb_state["has_ids"] and kb_state["has_agent"])
        self.assertEqual(kb_state["n_of_notes"], 3)

    def test_each_difference_has_its_kind_and_its_author(self) -> None:
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        self.rewrite(self.agent_kb, KELLY, "summary: Bet sizing.", "summary: The size of a bet.")
        self.rewrite(self.kb, KELLY, "[[Volatility]]", "[[Sharpe ratio]]")
        (self.agent_kb / "lessons").mkdir()
        (self.agent_kb / "lessons/Leverage.md").write_text("Size before you lever.")
        self.commit_agent()
        (self.kb / "Finance/Draft.md").write_text("A draft.")
        self.assertEqual(self.differences(), {
            SHARPE: {"text": AI}, KELLY: {"text": MINE, "index": AI}, "lessons/Leverage.md": {"single": AI},
            "Finance/Draft.md": {"single": MINE}})

    def test_a_link_that_only_changed_target_is_a_difference_in_the_links(self) -> None:
        self.rewrite(self.agent_kb, KELLY, "see [[Volatility]]", "see Volatility")
        self.assertEqual(self.differences(), {KELLY: {"links": AI}})

    def test_a_renamed_note_differs_in_its_name_alone(self) -> None:
        self.move_on_agent_side(SHARPE, "Finance/Quant/Sharpe.md")
        self.rewrite(self.agent_kb, VOLATILITY, "[[Sharpe ratio]]", "[[Sharpe]]")
        self.assertEqual(self.differences(), {SHARPE: {"name": AI}})

    def test_a_deleted_note_says_who_deleted_it(self) -> None:
        (self.kb / KELLY).unlink()
        run_git(self.agent_kb, "rm", "-q", VOLATILITY)
        self.commit_agent()
        self.assertEqual(self.differences(), {KELLY: {"single": MINE}, VOLATILITY: {"single": AI}})

    def test_a_private_folder_shows_its_notes_to_the_user_and_compares_nothing(self) -> None:
        (self.kb / "Health").mkdir()
        (self.kb / "Health/Checkup.md").write_text("Blood pressure readings.")
        kb.save_excluded(self.kb, ["Health"])
        [entry] = [entry for entry in self.sides.state()["entries"] if entry["mine"] == "Health/Checkup.md"]
        self.assertTrue(entry["private"])
        self.assertNotIn("kinds", entry)
        self.assertEqual(self.sides.note(entry["key"])[MINE]["body"], "Blood pressure readings.")
        self.assertEqual(self.sides.search("blood pressure"), [])

    def test_a_difference_left_hides_until_one_side_changes_again(self) -> None:
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        self.sides.leave([self.key(SHARPE)])
        self.assertEqual(self.differences(), {})
        self.rewrite(self.agent_kb, SHARPE, "Excess return", "Mean excess return")
        self.assertEqual(self.differences(), {SHARPE: {"text": AI}})
        self.assertEqual(self.sides.leave([self.key(SHARPE)])["label"], "Ignored Sharpe ratio")

    def test_the_user_shows_again_one_of_the_differences_they_left(self) -> None:
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.sides.leave([self.key(SHARPE)])
        self.sides.leave([self.key(KELLY)])
        self.assertEqual(self.sides.stop_leaving([self.key(SHARPE)])["label"], "Stopped ignoring Sharpe ratio")
        self.assertEqual(self.differences(), {SHARPE: {"text": AI}})
        self.sides.undo()
        self.assertEqual(self.differences(), {})

    def test_the_label_of_a_copy_names_the_part_it_changes(self) -> None:
        key, first_summary = self.key(SHARPE), self.sides.note(self.key(SHARPE))[AI]["summary"]
        self.sides.edit(key, AI, "summary", "Excess return.", first_summary)
        self.assertEqual(self.sides.copy([key], AI, ["summary"])["label"], "Copied the summary of Sharpe ratio to My KB")
        self.sides.edit(key, AI, "summary", "", "Excess return.")
        self.assertEqual(self.sides.copy([key], AI, ["summary"])["label"], "Deleted the summary of Sharpe ratio from My KB")
        user_text = self.sides.note(key)[MINE]["body"]
        self.assertEqual(self.sides.copy_passage(key, AI, "", "", user_text, user_text)["label"], "Deleted the passage from My KB")

    def test_the_passage_of_a_match_reads_without_markdown(self) -> None:
        self.rewrite(self.kb, SHARPE, "Return over volatility.", "## Use\n\n- **Return** over [[Kelly|the odds]], `mean` / $\\sigma$.\n\n| a_b | c |\n|---|---|")
        [match] = [match for match in self.sides.search("mean") if match["path"] == SHARPE]
        self.assertIn("Use Return over the odds, mean / \\sigma. a_b c", match["snippet"])

    def test_the_search_finds_names_words_and_the_agents_own_notes(self) -> None:
        (self.agent_kb / "lessons").mkdir()
        (self.agent_kb / "lessons/Leverage.md").write_text("Size before you lever the odds.")
        self.commit_agent()
        matches = self.sides.search("odds")
        self.assertEqual([(match["path"], match["side"], match["by"]) for match in matches],
                         [(KELLY, MINE, "words"), ("lessons/Leverage.md", AI, "words")])
        self.assertIn("And the odds", matches[0]["snippet"])
        self.assertEqual(self.sides.search("kelly")[0]["by"], "name")


class RenamingAndMoving(TwoSides):
    """A file or a folder with another name, in another folder, or both."""

    def add_to_both_sides(self, content_by_path: dict[str, str]) -> None:
        for path, content in content_by_path.items():
            (self.kb / path).parent.mkdir(parents=True, exist_ok=True)
            (self.kb / path).write_text(content)
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "More files")
        kb_ids.give_ids(self.kb)
        self.sides.sync()
        self.assertEqual(self.differences(), {})

    def move_on_user_side(self, source: str, destination: str) -> None:
        (self.kb / destination).parent.mkdir(parents=True, exist_ok=True)
        (self.kb / source).rename(self.kb / destination)

    def test_a_note_and_an_attachment_are_renamed_moved_or_both(self) -> None:
        self.add_to_both_sides({"Index.md": "The first note.", "curve.png": "A curve.", "Finance/cover.png": "A cover."})
        for source, destination, kinds in [
                ("Index.md", "Start.md", {"name": AI}), ("Index.md", "Finance/Index.md", {"folder": AI}),
                ("Index.md", "Finance/Start.md", {"name": AI, "folder": AI}), (KELLY, "Finance/Kelly.md", {"folder": AI}),
                (KELLY, "Kelly.md", {"folder": AI}), (KELLY, "Finance/Quant/Bets.md", {"name": AI}),
                ("curve.png", "line.png", {"name": AI}), ("Finance/cover.png", "Finance/front.png", {"name": AI}),
                ("Finance/cover.png", "front.png", {"name": AI, "folder": AI})]:
            with self.subTest(destination=destination):
                self.move_on_agent_side(source, destination)
                self.assertEqual(self.differences(), {source: kinds})
                run_git(self.agent_kb, "reset", "-q", "--hard", "HEAD~1")

    def test_a_folder_is_renamed_moved_or_both_as_one_difference(self) -> None:
        self.add_to_both_sides({"0-resources/curve.png": "A curve.", "0-resources/cover.png": "A cover."})
        for source, destination, kinds in [
                ("0-resources", "0-attachments", {"name": AI}), ("0-resources", "Finance/0-resources", {"folder": AI}),
                ("0-resources", "Finance/0-attachments", {"name": AI, "folder": AI}), ("Finance", "Money", {"name": AI}),
                ("Finance/Quant", "Finance/Methods", {"name": AI}), ("Finance/Quant", "Quant", {"folder": AI}),
                ("Finance/Quant", "Methods", {"name": AI, "folder": AI})]:
            with self.subTest(destination=destination):
                self.move_on_agent_side(source, destination)
                self.assertEqual(self.differences(), {source: kinds})
                run_git(self.agent_kb, "reset", "-q", "--hard", "HEAD~1")

    def test_a_folder_renamed_inside_a_renamed_folder_is_a_difference_of_its_own(self) -> None:
        self.move_on_agent_side("Finance", "Money")
        self.move_on_agent_side("Money/Quant", "Money/Methods")
        self.move_on_agent_side("Money/Methods/Kelly.md", "Money/Methods/Bets.md")
        self.assertEqual(self.differences(), {"Finance": {"name": AI}, "Finance/Quant": {"name": AI}, KELLY: {"name": AI}})
        self.assertEqual(self.sides.copy(["folder:Finance/Quant"], AI)["label"], "Renamed Quant to Methods in My KB")
        self.assertTrue((self.kb / "Finance/Methods/Kelly.md").exists())
        self.sides.copy(["folder:Finance"], AI)
        self.assertEqual(self.differences(), {"Money/Methods/Kelly.md": {"name": AI}})

    def test_a_renamed_folder_that_holds_one_renamed_folder_is_two_differences(self) -> None:
        self.add_to_both_sides({"Art/Color/Contrast.md": "Text needs 4.5:1."})
        self.move_on_agent_side("Art", "Design")
        self.move_on_agent_side("Design/Color", "Design/Colour")
        self.assertEqual(self.differences(), {"Art": {"name": AI}, "Art/Color": {"name": AI}})

    def test_each_side_is_the_author_of_its_own_rename(self) -> None:
        self.move_on_agent_side("Finance/Quant", "Finance/Methods")
        self.move_on_agent_side("Finance/Methods/Kelly.md", "Finance/Methods/Bets.md")
        self.move_on_user_side("Finance", "Money")
        self.move_on_user_side("Money/Quant/Kelly.md", "Money/Kelly.md")
        self.assertEqual(self.differences(), {"Money": {"name": MINE}, "Money/Quant": {"name": AI},
                                              "Money/Kelly.md": {"name": AI, "folder": MINE}})

    def test_a_renamed_attachment_folder_leaves_the_text_of_its_notes_alone(self) -> None:
        self.add_to_both_sides({
            "0-resources/curve.png": "A curve.", "0-resources/cover.png": "A cover.", "0-resources/plan.pdf": "A plan.",
            "Finance/cover.png": "Another cover.",
            "Finance/Charts.md": "![[0-resources/curve.png]] ![[plan.pdf]] and ![cover](../0-resources/cover.png)."})
        self.move_on_agent_side("0-resources", "0-attachments")
        self.rewrite(self.agent_kb, "Finance/Charts.md", "0-resources", "0-attachments")
        self.assertEqual(self.differences(), {"0-resources": {"name": AI}})
        (self.agent_kb / "0-attachments/cover.png").write_text("A new cover.")
        (self.agent_kb / "0-attachments/plan.pdf").unlink()
        (self.agent_kb / "0-attachments/map.png").write_text("A map.")
        self.commit_agent()
        self.assertEqual(self.differences(), {
            "0-resources": {"name": AI}, "0-resources/cover.png": {"text": AI}, "0-resources/plan.pdf": {"single": AI},
            "0-attachments/map.png": {"single": AI}})

    def test_a_folder_that_joins_another_moves_file_by_file(self) -> None:
        self.add_to_both_sides({"Ideas/Moat.md": "A lasting advantage.", "Methods/Bayes.md": "Update a belief.",
                                "Methods/Fermi.md": "Estimate in steps.", "Art/Color/Contrast.md": "Text needs 4.5:1."})
        self.move_on_agent_side("Ideas/Moat.md", "Methods/Moat.md")
        self.move_on_agent_side("Art/Color/Contrast.md", "Art/Contrast.md")
        self.assertEqual(self.differences(), {"Ideas/Moat.md": {"folder": AI}, "Art/Color/Contrast.md": {"folder": AI}})
        self.sides.copy([self.key("Art/Color/Contrast.md")], MINE)
        self.sides.copy([self.key("Ideas/Moat.md")], MINE)
        self.assertEqual(self.differences(), {})
        self.assertTrue((self.agent_kb / "Methods/Bayes.md").exists())

    def test_the_files_already_in_the_new_folder_stay_there(self) -> None:
        self.add_to_both_sides({"0-resources/curve.png": "A curve.", "0-resources/cover.png": "A cover.",
                                "0-attachments/map.png": "A map."})
        for path in ("0-resources/curve.png", "0-resources/cover.png"):
            self.move_on_agent_side(path, path.replace("resources", "attachments"))
        self.assertEqual(self.differences(), {"0-resources": {"name": AI}})
        for source in (AI, MINE):
            self.sides.copy(["folder:0-resources"], source)
            self.assertEqual(self.differences(), {})
            self.sides.undo()
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        self.sides.leave(["folder:0-resources"])
        self.sides.copy_all()
        self.assertTrue((self.kb / "0-attachments/map.png").exists() and (self.kb / "0-resources/curve.png").exists())

    def test_the_name_and_the_folder_cross_one_at_a_time(self) -> None:
        self.move_on_agent_side(KELLY, "Methods/Bets.md")
        self.rewrite(self.agent_kb, "Methods/Bets.md", "From the edge.", "From your edge.")
        kelly_key = self.key(KELLY)
        self.assertEqual(self.sides.copy([kelly_key], AI, ["name"])["label"], "Renamed Kelly to Bets in My KB")
        self.assertEqual(self.differences(), {"Finance/Quant/Bets.md": {"text": AI, "folder": AI}})
        self.assertEqual(self.sides.copy([kelly_key], AI, ["folder"])["label"], "Moved Bets to Methods in My KB")
        self.assertEqual(self.differences(), {"Methods/Bets.md": {"text": AI}})
        self.assertEqual(self.sides.undo()["label"], "Moved Bets to Methods in My KB")

    def test_the_labels_tell_a_rename_from_a_move(self) -> None:
        self.assertEqual(self.sides.place("folder:Finance/Quant", AI, folder="")["label"], "Moved Quant to the root folder")
        self.assertEqual(self.sides.copy(["folder:Finance/Quant"], MINE)["label"], "Moved Quant to Finance in AI KB")
        self.sides.place(self.key(SHARPE), AI, name="Sharpe")
        self.assertEqual(self.sides.copy([self.key(SHARPE)], AI)["label"],
                         "Renamed Sharpe ratio to Sharpe in My KB, updated the links in 1 note")
        self.move_on_agent_side("Finance/Quant", "Methods")
        self.assertEqual(self.sides.copy(["folder:Finance/Quant"], AI)["label"],
                         "Renamed Quant to Methods and moved it to the root folder in My KB")
        self.sides.create(AI, "Methods", "Bayes")
        self.assertEqual(self.sides.copy([self.key("Methods/Bayes.md", AI)], AI)["label"], "Added Bayes to My KB")

    def test_a_note_moves_into_the_folder_as_the_other_side_names_it(self) -> None:
        self.add_to_both_sides({"Art/Color.md": "Two hues.", "Art/Type.md": "One typeface."})
        self.move_on_agent_side("Art", "Design")
        self.move_on_agent_side(KELLY, "Design/Kelly.md")
        self.assertEqual(self.differences(), {"Art": {"name": AI}, KELLY: {"folder": AI}})
        self.assertEqual(self.sides.copy([self.key(KELLY)], AI)["label"], "Moved Kelly to Art in My KB")
        self.assertEqual(self.differences(), {"Art": {"name": AI}})


class WithMoreFiles(TwoSides):
    """More files on both sides, all with an id or none."""

    HAS_IDS = True
    TEXT_BY_PATH: dict[str, str] = {}

    def setUp(self) -> None:
        give_ids = kb_ids.give_ids if self.HAS_IDS else ai_copy.open_copy
        with mock.patch.object(kb_ids, "give_ids", give_ids):
            super().setUp()
        for path, text in self.TEXT_BY_PATH.items():
            (self.kb / path).parent.mkdir(parents=True, exist_ok=True)
            (self.kb / path).write_text(text)
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "More files")
        give_ids(self.kb)
        self.sides.sync()
        self.assertEqual(self.differences(), {})


class ReusingAFolderName(WithMoreFiles):
    """A folder that takes the name another one had, both one difference each."""

    TEXT_BY_PATH = {
        "Archive/Rent.md": "Paid monthly, see [[Moat]].", "Archive/Water.md": "Paid yearly.", "Archive/cover.png": "A tap.",
        "Ideas/Moat.md": "A lasting advantage.", "Ideas/Bayes.md": "Update a belief.", "Ideas/cover.png": "A lamp.",
        "Ideas/Drafts/Fermi.md": "Estimate in steps, see [[Water]]."}

    def rename_folders(self, root: Path, new_folder_by_folder: dict[str, str]) -> None:
        for folder in new_folder_by_folder:
            (root / folder).rename(root / f"{folder} waits")
        for folder, new_folder in new_folder_by_folder.items():
            (root / f"{folder} waits").rename(root / new_folder)

    def check_every_way_to_take_it(self, new_folder_by_folder: dict[str, str], label: str) -> None:
        user_files = self.files_of(self.kb)
        self.rename_folders(self.agent_kb, new_folder_by_folder)
        self.commit_agent()
        agent_files = self.files_of(self.agent_kb)
        differences = {folder: {"name": AI} for folder in new_folder_by_folder}
        self.assertEqual(self.differences(), differences)
        self.assertIn(label, self.sides.copy(["folder:Ideas"], AI)["label"])
        self.sides.undo()
        for take in (lambda: self.sides.copy(["folder:Ideas"], AI), self.sides.copy_all,
                     lambda: self.sides.copy(["folder:Archive", "folder:Ideas"], AI)):
            take()
            self.assertEqual(self.differences(), {})
            self.assertEqual(self.files_of(self.kb).keys(), agent_files.keys())
            self.sides.sync()
            self.sides.undo()
            self.sides.sync()
            self.assertEqual((self.files_of(self.kb), self.files_of(self.agent_kb)), (user_files, agent_files))
            self.assertEqual(self.differences(), differences)
        self.sides.copy(["folder:Archive", "folder:Ideas"], MINE)
        self.assertEqual((self.differences(), self.files_of(self.agent_kb).keys()), ({}, user_files.keys()))
        self.sides.undo()
        self.assertEqual((self.differences(), self.files_of(self.agent_kb)), (differences, agent_files))
        self.assertEqual(run_git(self.agent_kb, "status", "--porcelain"), "")

    def test_a_folder_takes_the_name_of_one_renamed_too(self) -> None:
        self.check_every_way_to_take_it({"Archive": "Old", "Ideas": "Archive"},
                                        "Renamed Ideas to Archive, renamed Archive to Old in My KB")

    def test_two_folders_swap_names(self) -> None:
        self.check_every_way_to_take_it({"Archive": "Ideas", "Ideas": "Archive"},
                                        "Renamed Ideas to Archive, renamed Archive to Ideas in My KB")

    def test_the_swap_of_the_user_reaches_the_agent(self) -> None:
        self.rename_folders(self.kb, {"Archive": "Ideas", "Ideas": "Archive"})
        self.assertEqual(self.differences(), {"Ideas": {"name": MINE}, "Archive": {"name": MINE}})
        self.sides.sync()
        self.assertEqual(self.differences(), {})
        self.assertEqual(self.files_of(self.agent_kb).keys(), self.files_of(self.kb).keys())

    def test_a_file_the_swap_left_in_place_stays(self) -> None:
        (self.kb / "Archive/Gas.md").write_text("Paid every two months.")
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "One more note")
        self.sides.sync()
        self.rename_folders(self.agent_kb, {"Archive": "Ideas", "Ideas": "Archive"})
        (self.agent_kb / "Ideas/Gas.md").rename(self.agent_kb / "Archive/Gas.md")
        self.commit_agent()
        user_files = self.files_of(self.kb)
        self.sides.copy(["folder:Archive"], AI)
        self.assertEqual(self.files_of(self.kb).keys(), self.files_of(self.agent_kb).keys())
        self.sides.undo()
        self.assertEqual(self.files_of(self.kb), user_files)


class ReusingAFolderNameWithoutIds(ReusingAFolderName):
    HAS_IDS = False


class KeepingFolderMoves(WithMoreFiles):
    """The user takes one of the agent's folder changes, and the next sync leaves the other ones as differences."""

    TEXT_BY_PATH = {
        "0-resources/Tools.md": "A list of tools.", "0-resources/People.md": "People to read.",
        "0-resources/Books.md": "Books to read.", "0-resources/Films.md": "Films to watch.",
        "0-resources/Courses.md": "Courses to take.", "0-resources/Focus.md": "One task at a time.",
        "0-resources/Deep/Work.md": "An hour at a time, no phone.", "0-resources/Calm/Breath.md": "Four seconds in.",
        "0-resources/Rest/Sleep.md": "Eight hours a night.",
        # A subfolder with less than half of the notes, half of them and most of them, that one in a subfolder of its own.
        "Trips/Rome.md": "By train.", "Trips/Oslo.md": "By boat.", "Trips/Past/Bern.md": "In the snow.",
        "Food/Bread.md": "Flour and water.", "Food/Soup.md": "Leeks and potatoes.", "Food/Sweets/Cake.md": "Three eggs.",
        "Food/Sweets/Flan.md": "Burnt sugar.", "Body/Sport.md": "Twice a week.", "Body/Diet.md": "Mostly plants.",
        "Body/Sleep/Naps.md": "Twenty minutes.", "Body/Sleep/Dreams/Lucid.md": "Look at your hands.",
        "Body/Sleep/Dreams/Bad.md": "Late dinners.", "Body/Sleep/Dreams/Falling.md": "A jerk of the leg.",
        "Life/Plan.md": "One page a year."}
    NEW_FOLDER_BY_SUBFOLDER = {"Trips/Past": "Life/Past", "Food/Sweets": "Life/Sweets", "Body/Sleep": "Life/Sleep"}
    NEW_NAME_BY_FOLDER = {"Trips": "Travel", "Food": "Kitchen", "Body": "Health"}

    def check_after_sync(self, differences: dict[str, dict[str, str]]) -> None:
        """The sync leaves the agent's files in their place and the differences as they are."""
        agent_paths = set(self.files_of(self.agent_kb))
        self.assertEqual(self.differences(), differences)
        self.sides.sync()
        self.assertEqual(set(self.files_of(self.agent_kb)), agent_paths)
        self.assertEqual(self.differences(), differences)

    def test_what_the_agent_moved_out_of_a_renamed_folder_stays_a_difference(self) -> None:
        # Into a new folder, one that exists and the root folder.
        for name, new_folder in (("Focus.md", "Mind/"), ("Deep", "Mind/"), ("Calm", "Finance/"), ("Rest", "")):
            self.move_on_agent_side(f"0-resources/{name}", new_folder + name)
        self.move_on_agent_side("0-resources", "0-attachments")
        self.sides.copy(["folder:0-resources"], AI)
        self.check_after_sync({f"0-attachments/{name}": {"folder": AI} for name in ("Focus.md", "Deep", "Calm", "Rest")})

    @staticmethod
    def move_folders(root: Path, new_folder_by_folder: dict[str, str]) -> None:
        for folder, new_folder in new_folder_by_folder.items():
            (root / new_folder).parent.mkdir(exist_ok=True)
            (root / folder).rename(root / new_folder)

    def test_a_subfolder_the_agent_moved_leaves_the_rename_to_its_folder_whatever_its_size(self) -> None:
        self.move_folders(self.agent_kb, {**self.NEW_FOLDER_BY_SUBFOLDER, **self.NEW_NAME_BY_FOLDER})
        self.commit_agent()
        renames = {folder: {"name": AI} for folder in self.NEW_NAME_BY_FOLDER}
        moves = {subfolder: {"folder": AI} for subfolder in self.NEW_FOLDER_BY_SUBFOLDER}
        self.check_after_sync({**renames, **moves})
        for folder, new_folder in self.NEW_NAME_BY_FOLDER.items():
            self.sides.copy([f"folder:{folder}"], AI)
            self.assertFalse((self.kb / folder).exists())
        self.check_after_sync({f"{new_folder}/{name_of(subfolder)}": {"folder": AI} for subfolder, new_folder
                               in zip(self.NEW_FOLDER_BY_SUBFOLDER, self.NEW_NAME_BY_FOLDER.values())})
        for _ in self.NEW_NAME_BY_FOLDER:
            self.sides.undo()
        self.check_after_sync({**renames, **moves})
        for subfolder in self.NEW_FOLDER_BY_SUBFOLDER:
            self.sides.copy([f"folder:{subfolder}"], AI)
        self.check_after_sync(renames)
        self.sides.copy([f"folder:{folder}" for folder in renames], AI)
        self.check_after_sync({})
        self.assertEqual(self.files_of(self.kb).keys(), self.files_of(self.agent_kb).keys())

    def test_a_subfolder_the_user_moved_leaves_the_rename_to_its_folder_whatever_its_size(self) -> None:
        new_folder_by_subfolder = {folder: f"Mind/{name_of(folder)}" for folder in self.NEW_FOLDER_BY_SUBFOLDER}
        self.move_folders(self.kb, {**new_folder_by_subfolder, **self.NEW_NAME_BY_FOLDER})
        self.assertEqual(self.differences(), {**{folder: {"name": MINE} for folder in self.NEW_NAME_BY_FOLDER.values()},
                                              **{folder: {"folder": MINE} for folder in new_folder_by_subfolder.values()}})
        self.sides.sync()
        self.assertEqual(self.differences(), {})
        self.assertEqual(self.files_of(self.agent_kb).keys(), self.files_of(self.kb).keys())

    def test_a_new_note_goes_to_the_folder_the_agent_renamed_with_few_of_its_notes_left(self) -> None:
        self.move_on_agent_side("Food/Sweets", "Life/Sweets")
        self.move_on_agent_side("Food/Soup.md", "Trips/Soup.md")
        self.move_on_agent_side("Food", "Kitchen")
        (self.kb / "Food/Rice.md").write_text("Rinse it first.")
        self.sides.sync()
        self.assertTrue((self.agent_kb / "Kitchen/Rice.md").exists() and not (self.agent_kb / "Food").exists())
        self.assertEqual(self.differences(), {"Food": {"name": AI}, "Food/Sweets": {"folder": AI}, "Food/Soup.md": {"folder": AI}})

    def test_the_name_and_the_place_of_a_folder_cross_one_at_a_time(self) -> None:
        self.move_on_agent_side("0-resources/Deep", "Finance/Focus")
        self.sides.copy(["folder:0-resources/Deep"], AI, ["name"])
        self.check_after_sync({"0-resources/Focus": {"folder": AI}})
        self.sides.undo()
        self.sides.sync()
        self.sides.copy(["folder:0-resources/Deep"], AI, ["folder"])
        self.check_after_sync({"Finance/Deep": {"name": AI}})

    def test_a_new_note_stays_with_the_notes_of_its_folder(self) -> None:
        self.move_on_agent_side("0-resources/Deep", "Mind/Deep")
        self.move_on_agent_side("0-resources", "0-attachments")
        (self.agent_kb / "Mind/Deep/Flow.md").write_text("No clock in sight.")
        self.commit_agent()
        self.sides.copy(["folder:0-resources"], AI)
        self.sides.copy([self.key("Mind/Deep/Flow.md", AI)], AI)
        (self.kb / "0-attachments/Deep/Walks.md").write_text("Think on your feet.")
        self.sides.sync()
        self.assertEqual({path for path in self.files_of(self.agent_kb) if "Deep" in path},
                         {f"Mind/Deep/{name}.md" for name in ("Work", "Flow", "Walks")})
        self.assertEqual(self.differences(), {"0-attachments/Deep": {"folder": AI}})


class KeepingFolderMovesWithoutIds(KeepingFolderMoves):
    HAS_IDS = False


class Editing(TwoSides):
    def test_typing_saves_the_note_and_makes_one_step_of_the_history(self) -> None:
        for typed, base in [("Return", "Return over volatility."), ("Return per risk", "Return")]:
            self.sides.edit(self.key(SHARPE), MINE, "body", typed, base)
        self.assertEqual(self.body(self.kb, SHARPE), "Return per risk")
        self.sides.undo()
        self.assertEqual(self.body(self.kb, SHARPE), "Return over volatility.")
        with self.assertRaises(kb.Invalid):
            self.sides.undo()
        self.sides.redo()
        self.assertEqual(self.body(self.kb, SHARPE), "Return per risk")

    def test_an_edit_made_meanwhile_elsewhere_stays_beside_the_users(self) -> None:
        key, old_body = self.key(KELLY), self.body(self.kb, KELLY)
        self.rewrite(self.kb, KELLY, "From the edge.", "From the edge you have.")
        edit_reply = self.sides.edit(key, MINE, "body", old_body + "\n\nHalf of it.", old_body)
        self.assertIn("From the edge you have.", edit_reply["saved"])
        self.assertTrue(self.body(self.kb, KELLY).endswith("Half of it."))

    def test_an_edit_made_elsewhere_during_the_save_joins_the_users(self) -> None:
        run_change = self.sides._run

        def run_after_another_edit(change: kb_history.Change) -> dict:
            self.sides._run = run_change
            self.rewrite(self.kb, SHARPE, "Return", "Mean return")
            return run_change(change)

        old_body, self.sides._run = self.body(self.kb, SHARPE), run_after_another_edit
        self.sides.edit(self.key(SHARPE), MINE, "body", old_body + " Typed", old_body)
        self.assertEqual(self.body(self.kb, SHARPE), old_body.replace("Return", "Mean return") + " Typed")

    def test_an_undo_never_covers_an_edit_made_in_another_program(self) -> None:
        self.sides.edit(self.key(SHARPE), MINE, "body", "Return per risk", "Return over volatility.")
        self.rewrite(self.kb, SHARPE, "per risk", "per unit of risk")
        with self.assertRaises(kb.Changed):
            self.sides.undo()
        self.assertEqual(self.body(self.kb, SHARPE), "Return per unit of risk")

    def test_the_edits_of_one_note_on_the_agents_side_are_one_commit(self) -> None:
        head = run_git(self.agent_kb, "rev-parse", "HEAD")
        for typed, base in [("Return", "Return over volatility."), ("Return per risk", "Return")]:
            self.sides.edit(self.key(SHARPE), AI, "body", typed, base)
        self.assertEqual(run_git(self.agent_kb, "rev-parse", "HEAD~1"), head)
        self.assertEqual(run_git(self.agent_kb, "status", "--porcelain"), "")
        self.assertEqual(self.body(self.kb, SHARPE), "Return over volatility.")
        self.assertEqual(self.differences(), {SHARPE: {"text": AI}})
        self.sides.undo()
        self.assertEqual(run_git(self.agent_kb, "rev-parse", "HEAD"), head)

    def test_the_agents_open_work_stays_out_of_the_users_commit(self) -> None:
        (self.agent_kb / KELLY).write_text("The agent is writing.")
        run_git(self.agent_kb, "add", KELLY)
        self.sides.edit(self.key(SHARPE), AI, "body", "Return per risk", "Return over volatility.")
        self.assertEqual(run_git(self.agent_kb, "show", "--name-only", "--format=", "HEAD").strip(), SHARPE)
        self.assertEqual(run_git(self.agent_kb, "status", "--porcelain").strip(), f"M  {KELLY}")

    def test_a_rename_carries_the_links_on_its_side_and_undoes_whole(self) -> None:
        rename_reply = self.sides.place(self.key(SHARPE), MINE, name="Sharpe")
        self.assertIn("updated the links in 1 note", rename_reply["label"])
        self.assertIn("[[Sharpe]]", self.body(self.kb, VOLATILITY))
        self.assertIn("[[Sharpe ratio]]", self.body(self.agent_kb, VOLATILITY))
        self.assertEqual(self.differences(), {"Finance/Quant/Sharpe.md": {"name": MINE}})
        self.sides.undo()
        self.assertTrue((self.kb / SHARPE).is_file())
        self.assertIn("[[Sharpe ratio]]", self.body(self.kb, VOLATILITY))

    def test_a_note_never_takes_the_place_of_another(self) -> None:
        with self.assertRaises(kb.Invalid):
            self.sides.place(self.key(SHARPE), MINE, name="kelly")
        self.sides.place(self.key(SHARPE), MINE, name="sharpe ratio")
        self.assertIn("sharpe ratio.md", [file.name for file in (self.kb / "Finance/Quant").iterdir()])

    def test_a_rename_in_the_case_alone_reaches_the_agent(self) -> None:
        (self.agent_kb / "Draft.md").write_text("A draft of the agent.")
        run_git(self.agent_kb, "add", "-A")
        for path, name, new_path in ((SHARPE, "sharpe Ratio", "Finance/Quant/sharpe Ratio.md"),
                                     ("folder:Finance", "finance", "finance/Quant/sharpe Ratio.md")):
            self.sides.place(path if path.startswith("folder:") else self.key(path, AI), AI, name=name)
            listed_paths = run_git(self.agent_kb, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
            self.assertIn(new_path, listed_paths)
            self.assertEqual(len(listed_paths), len({listed_path.casefold() for listed_path in listed_paths}))
            self.assertEqual(run_git(self.agent_kb, "status", "--porcelain").splitlines(), ["A  Draft.md"])
        self.sides.undo()
        self.sides.undo()
        self.assertIn(SHARPE, run_git(self.agent_kb, "ls-tree", "-r", "--name-only", "HEAD").splitlines())
        self.assertEqual(self.differences(), {"Draft.md": {"single": AI}})

    def test_a_private_folder_stays_private_under_its_new_name(self) -> None:
        (self.kb / "Health").mkdir()
        (self.kb / "Health/Checkup.md").write_text("Blood pressure readings.")
        kb.save_excluded(self.kb, ["Health"])
        self.sides.place("folder:Health", MINE, name="Body")
        self.assertEqual(kb.excluded(self.kb), ["Body"])
        self.sides.undo()
        self.assertEqual(kb.excluded(self.kb), ["Health"])

    def test_a_folder_moves_into_one_that_exists(self) -> None:
        (self.kb / "Methods/Quant").mkdir(parents=True)
        (self.kb / "Methods/Quant/Bayes.md").write_text("Update a belief.")
        self.sides.place("folder:Finance/Quant", MINE, folder="Methods")
        self.assertEqual(sorted(file.name for file in (self.kb / "Methods/Quant").iterdir()),
                         ["Bayes.md", "Kelly.md", "Sharpe ratio.md"])
        with self.assertRaises(kb.Invalid):
            self.sides.place("folder:Methods", MINE, folder="Methods/Quant")

    def test_new_notes_and_folders_get_a_free_name_and_an_id(self) -> None:
        first_key = self.sides.create(MINE, "Finance")["note"]
        self.sides.create(MINE, "Finance")
        self.assertTrue((self.kb / "Finance/Untitled 2.md").is_file())
        self.assertEqual(self.key("Finance/Untitled.md"), first_key)
        self.sides.create_folder(AI, "Ideas")
        self.assertIn("Ideas", self.sides.state()["folders"][AI])
        self.assertNotIn("Ideas", self.sides.state()["folders"][MINE])
        for folder in ("../outside", ".git/hooks", "a/../../b"):
            with self.assertRaises(kb.Invalid):
                self.sides.create(MINE, folder)

    def test_a_deleted_note_waits_in_the_trash_for_the_undo(self) -> None:
        sharpe_text = (self.kb / SHARPE).read_text()
        self.sides.delete(self.key(SHARPE), MINE)
        self.assertFalse((self.kb / SHARPE).exists())
        self.assertEqual([file.read_text() for file in (page_data.HOME / "trash" / "kb").rglob("*.md")], [sharpe_text])
        self.sides.undo()
        self.assertEqual((self.kb / SHARPE).read_text(), sharpe_text)

    def test_a_pasted_image_goes_into_the_attachment_folder(self) -> None:
        (self.kb / ".obsidian/app.json").write_text(json.dumps({"attachmentFolderPath": "0-resources"}))
        pasted_image_name = self.sides.paste(MINE, "image/png", PIXEL)["name"]
        self.assertRegex(pasted_image_name, r"^Pasted image \d{14}\.png$")
        self.assertEqual((self.kb / "0-resources" / pasted_image_name).read_bytes(), base64.b64decode(PIXEL))
        names = [self.sides.paste(MINE, "application/pdf", PIXEL, "Paper: one.pdf")["name"] for _ in range(2)]
        self.assertEqual(names, ["Paper one.pdf", "Paper one 2.pdf"])
        with self.assertRaises(kb.Invalid):
            self.sides.paste(MINE, "application/zip", PIXEL, "notes.zip")


class Copying(TwoSides):
    def test_taking_the_agents_note_changes_the_users_file_alone(self) -> None:
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        head = run_git(self.kb, "rev-parse", "HEAD")
        self.sides.copy([self.key(SHARPE)], AI)
        self.assertEqual(self.body(self.kb, SHARPE), "Excess return over volatility.")
        self.assertEqual(run_git(self.kb, "rev-parse", "HEAD"), head)
        self.assertEqual(self.differences(), {})

    def test_sending_the_users_note_commits_it_on_the_agents_branch(self) -> None:
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Excess return over volatility.")
        self.sides.copy([self.key(SHARPE)], MINE)
        self.assertEqual(self.body(self.agent_kb, SHARPE), "Return over volatility.")
        self.assertEqual(run_git(self.agent_kb, "status", "--porcelain"), "")

    def test_copied_links_take_the_names_of_the_other_side(self) -> None:
        self.move_on_agent_side(VOLATILITY, "Finance/Vol.md")
        self.rewrite(self.agent_kb, KELLY, "see [[Volatility]]", "always see [[Vol]]")
        self.sides.copy([self.key(KELLY)], AI)
        self.assertIn("always see [[Volatility]]", self.body(self.kb, KELLY))
        self.assertEqual(self.differences(), {VOLATILITY: {"name": AI}})

    def test_one_part_crosses_alone(self) -> None:
        self.rewrite(self.agent_kb, KELLY, "summary: Bet sizing.", "summary: The size of a bet.")
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.sides.copy([self.key(KELLY)], AI, ["summary"])
        self.assertIn('summary: "The size of a bet."', (self.kb / KELLY).read_text())
        self.assertIn("From the edge.", self.body(self.kb, KELLY))
        self.assertEqual(self.differences(), {KELLY: {"text": AI}})

    def test_a_passage_crosses_alone(self) -> None:
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.rewrite(self.agent_kb, KELLY, "And the odds", "Then the odds")
        base = self.body(self.kb, KELLY)
        before, after = base.split("From the edge.")
        self.sides.copy_passage(self.key(KELLY), AI, before, "From your edge.", after, base)
        self.assertIn("From your edge.\n\nAnd the odds", self.body(self.kb, KELLY))
        with self.assertRaises(kb.Changed):
            self.sides.copy_passage(self.key(KELLY), AI, before, "From your edge.", after, base)

    def test_a_note_of_the_agents_alone_arrives_with_its_picture(self) -> None:
        (self.agent_kb / "lessons").mkdir()
        (self.agent_kb / "lessons/Leverage.md").write_text("Size before you lever. ![[curve.png]]")
        (self.agent_kb / "lessons/curve.png").write_bytes(base64.b64decode(PIXEL))
        self.commit_agent()
        self.sides.copy([self.key("lessons/Leverage.md", AI)], AI)
        self.assertEqual((self.kb / "lessons/curve.png").read_bytes(), base64.b64decode(PIXEL))
        self.assertEqual(self.differences(), {})

    def test_taking_a_deletion_deletes_the_note(self) -> None:
        run_git(self.agent_kb, "rm", "-q", KELLY)
        self.commit_agent()
        self.sides.copy([self.key(KELLY)], AI)
        self.assertFalse((self.kb / KELLY).exists())
        self.sides.undo()
        self.assertTrue((self.kb / KELLY).exists())

    def test_every_summary_crosses_at_once(self) -> None:
        for path in (KELLY, SHARPE):
            file = self.agent_kb / path
            file.write_text(note_text.with_part(path, file.read_text(), "summary", f"About {file.stem}."))
        self.commit_agent()
        self.assertEqual(self.sides.copy_kind("index", AI)["label"], "Copied the properties of 2 notes to My KB")
        self.assertEqual(self.differences(), {})
        self.sides.undo()
        self.assertEqual(len(self.differences()), 2)

    def test_the_users_edits_reach_the_agent_unless_it_is_at_work(self) -> None:
        self.sides.edit(self.key(SHARPE), MINE, "body", "Return per risk", "Return over volatility.")
        (self.agent_kb / KELLY).write_text("The agent is writing.")
        self.assertFalse(self.sides.sync())
        self.commit_agent()
        self.assertTrue(self.sides.sync())
        self.assertEqual(self.body(self.agent_kb, SHARPE), "Return per risk")


class CopyingAll(TwoSides):
    """Every change of the agent, in one step."""

    def test_my_kb_takes_everything_the_agent_changed_and_one_undo_gives_it_back(self) -> None:
        (self.kb / ".obsidian/app.json").write_text(json.dumps({"attachmentFolderPath": "0-resources", "theme": "moon"}))
        self.sides.paste(MINE, "image/png", PIXEL)
        self.sides.sync()
        (self.agent_kb / "Finance/Sizing").mkdir()
        for source, destination in ((SHARPE, "Finance/Sizing/Kelly.md"), (KELLY, "Finance/Sizing/Bets.md"),
                                    ("0-resources", "0-attachments")):
            run_git(self.agent_kb, "mv", source, destination)
        run_git(self.agent_kb, "rm", "-q", VOLATILITY)
        (self.agent_kb / "Finance/0-resources.md").write_text("The tools of [[Bets]].")
        (self.agent_kb / "Finance/Sizing/Bets.md").write_text(
            (self.agent_kb / "Finance/Sizing/Bets.md").read_text().replace("see [[Volatility]]", "see [[Finance/Sizing/Kelly]]"))
        self.commit_agent()
        before = self.files_of(self.kb)

        self.assertIn("Copied 6 changes to My KB", self.sides.copy_all()["label"])
        ours, theirs = self.files_of(self.kb), self.files_of(self.agent_kb)
        self.assertEqual(json.loads(ours.pop(".obsidian/app.json")), {"attachmentFolderPath": "0-attachments", "theme": "moon"})
        theirs.pop(".obsidian/app.json")
        self.assertEqual(ours, theirs)
        self.assertEqual(self.differences(), {})
        self.assertFalse((self.kb / "Finance/Quant").exists() or (self.kb / "0-resources").exists())
        self.assertEqual(list((self.kb / ".kulmine").glob("moving-*")), [])

        self.sides.undo()
        self.assertEqual(self.files_of(self.kb), before)
        self.assertFalse((self.kb / "Finance/Sizing").exists() or (self.kb / "0-attachments").exists())
        self.sides.redo()
        self.assertTrue((self.kb / "Finance/Sizing/Bets.md").exists())

    def test_a_folder_the_user_filled_meanwhile_stays_after_the_undo(self) -> None:
        self.move_on_agent_side(KELLY, "Finance/Sizing/Kelly.md")
        self.sides.copy_all()
        (self.kb / "Finance/Sizing/Bets.md").write_text("Mine.")
        self.sides.undo()
        self.assertTrue((self.kb / KELLY).exists())
        self.assertEqual([file.name for file in (self.kb / "Finance/Sizing").iterdir()], ["Bets.md"])

    def test_the_message_counts_the_changes_where_the_users_version_won(self) -> None:
        self.sides.sync()
        for folder, words in ((self.agent_kb, "Return over risk."), (self.kb, "Return per unit of risk.")):
            self.rewrite(folder, SHARPE, "Return over volatility.", words)
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.assertEqual(self.sides.copy_all()["label"],
                         "Copied 1 change to My KB, kept your version of 1 note you both changed")
        self.assertEqual(self.body(self.kb, SHARPE), "Return per unit of risk.")

    def test_it_says_that_only_the_users_version_was_left(self) -> None:
        self.sides.sync()
        for folder, words in ((self.agent_kb, "Return over risk."), (self.kb, "Return per unit of risk.")):
            self.rewrite(folder, SHARPE, "Return over volatility.", words)
        with self.assertRaisesRegex(kb.Invalid, "your version stays"):
            self.sides.copy_all()

    def test_the_users_latest_edits_stay(self) -> None:
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.rewrite(self.kb, KELLY, "And the odds", "And always the odds")
        self.rewrite(self.kb, SHARPE, "Return over volatility.", "Return per unit of risk.")
        self.sides.copy_all()
        self.assertIn("From your edge.\n\nAnd always the odds", self.body(self.kb, KELLY))
        self.assertEqual(self.body(self.kb, SHARPE), "Return per unit of risk.")

    def test_a_difference_the_user_left_stays_and_its_links_follow_the_rest(self) -> None:
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.move_on_agent_side(VOLATILITY, "Finance/Vol.md")
        self.sides.sync()
        self.sides.leave([self.key(KELLY)])
        self.sides.copy_all()
        self.assertEqual(self.body(self.kb, KELLY), "From the edge.\n\nAnd the odds, see [[Vol]].")
        self.assertTrue((self.kb / "Finance/Vol.md").exists())

    def test_a_private_folder_follows_its_folder_and_stays_private(self) -> None:
        (self.kb / "Finance/Quant/Diary").mkdir()
        (self.kb / "Finance/Quant/Diary/Losses.md").write_text("On [[Kelly]].")
        kb.save_excluded(self.kb, ["Finance/Quant/Diary"])
        self.sides.sync()
        for path in (KELLY, SHARPE):
            self.move_on_agent_side(path, path.replace("Quant", "Trading").replace("Kelly", "Bets"))
        for copy_changes in (self.sides.copy_all, lambda: self.sides.copy([self.key(KELLY), "folder:Finance/Quant"], AI)):
            copy_changes()
            self.assertEqual((self.kb / "Finance/Trading/Diary/Losses.md").read_text(), "On [[Bets]].")
            self.assertEqual(kb.excluded(self.kb), ["Finance/Trading/Diary"])
            self.sides.undo()
            self.assertEqual(kb.excluded(self.kb), ["Finance/Quant/Diary"])

    def test_a_file_git_ignores_stays(self) -> None:
        (self.kb / ".gitignore").write_text("*.log\n")
        (self.kb / "Finance/run.log").write_text("A run.")
        self.rewrite(self.agent_kb, KELLY, "From the edge.", "From your edge.")
        self.sides.copy_all()
        self.assertEqual((self.kb / "Finance/run.log").read_text(), "A run.")

    def test_the_agents_instructions_come_along_and_its_settings_do_not(self) -> None:
        (self.kb / ".claude").mkdir()
        (self.kb / ".claude/CLAUDE.md").write_text("Attachments: `0-resources`.")
        self.sides.sync()
        (self.agent_kb / ".claude/CLAUDE.md").write_text("Attachments: `0-attachments`.")
        (self.agent_kb / ".claude/settings.json").write_text('{"hooks": {}}')
        self.commit_agent()
        self.sides.copy_all()
        self.assertEqual((self.kb / ".claude/CLAUDE.md").read_text(), "Attachments: `0-attachments`.")
        self.assertFalse((self.kb / ".claude/settings.json").exists())

    def test_a_folder_leaves_with_its_hidden_note_and_stays_with_a_program_s_file(self) -> None:
        (self.kb / "Finance/Quant/..md").write_text("A note called with a dot.")
        self.sides.sync()
        for path in (KELLY, SHARPE, "Finance/Quant/..md"):
            self.move_on_agent_side(path, path.replace("Quant", "Trading"))
        self.sides.copy_all()
        self.assertFalse((self.kb / "Finance/Quant").exists())
        self.assertEqual((self.kb / "Finance/Trading/..md").read_text(), "A note called with a dot.")
        self.sides.undo()
        (self.kb / ".gitignore").write_text(".cache\n")
        (self.kb / "Finance/Quant/.cache").write_text("Of a program.")
        self.sides.copy_all()
        self.assertEqual([file.name for file in (self.kb / "Finance/Quant").iterdir()], [".cache"])

    def test_a_folder_takes_the_new_case_of_its_name(self) -> None:
        self.sides.sync()
        run_git(self.agent_kb, "mv", "Finance/Quant", "Finance/moving")
        run_git(self.agent_kb, "mv", "Finance/moving", "Finance/quant")
        self.commit_agent()
        self.sides.copy_all()
        self.assertEqual(self.differences(), {})
        self.assertIn("quant", [folder.name for folder in (self.kb / "Finance").iterdir()])

    def test_it_waits_for_the_agents_open_work(self) -> None:
        self.sides.sync()
        (self.agent_kb / KELLY).write_text("The agent is writing.")
        with self.assertRaises(kb.Changed):
            self.sides.copy_all()
        run_git(self.agent_kb, "checkout", "-q", "--", ".")
        with self.assertRaises(kb.Invalid):
            self.sides.copy_all()


class UndoingAfterASync(TwoSides):
    """The agent's changes the user took, gave back, and still finds in AI KB."""

    def setUp(self) -> None:
        super().setUp()
        self.sides.sync()
        self.move_on_agent_side("Finance/Quant", "Finance/Methods")
        self.move_on_agent_side("Finance/Methods/Sharpe ratio.md", "Finance/Methods/Sharpe.md")
        self.rewrite(self.agent_kb, "Finance/Methods/Kelly.md", "From the edge.", "From your edge.")
        run_git(self.agent_kb, "rm", "-q", VOLATILITY)
        (self.agent_kb / "Leverage.md").write_text(note_text.with_id("Leverage.md", "Size before you lever.", note_text.new_id()))
        self.commit_agent()

    def test_every_way_to_take_a_change_gives_it_back_to_the_differences_alone(self) -> None:
        differences, agent_tree = self.differences(), run_git(self.agent_kb, "rev-parse", "HEAD^{tree}")
        kelly_key, user_text = self.key(KELLY), self.body(self.kb, KELLY)
        taken_keys = [entry["key"] for entry in self.sides.state()["entries"] if entry.get("kinds")]
        take_by_way = {
            "all": self.sides.copy_all, "each one": lambda: [self.sides.copy([key], AI) for key in taken_keys],
            "together": lambda: self.sides.copy(taken_keys, AI), "a kind": lambda: self.sides.copy_kind("text", AI),
            "a passage": lambda: self.sides.copy_passage(kelly_key, AI, "", "From your edge.",
                                                         user_text.removeprefix("From the edge."), user_text)}
        for way, take in take_by_way.items():
            with self.subTest(way=way):
                take()
                self.assertTrue(self.sides.sync())
                while self.sides.history.past:
                    self.sides.undo()
                    self.sides.sync()
                self.assertEqual(self.differences(), differences)
                self.assertEqual(run_git(self.agent_kb, "rev-parse", "HEAD^{tree}"), agent_tree)
                self.assertTrue((self.kb / KELLY).exists() and not (self.kb / "Leverage.md").exists())

    def test_the_redo_and_a_second_undo_work_the_same(self) -> None:
        differences = self.differences()
        self.sides.copy_all()
        self.sides.sync()
        for _ in range(2):
            self.sides.undo()
            self.sides.sync()
            self.assertEqual(self.differences(), differences)
            self.sides.redo()
            self.sides.sync()
            self.assertEqual(self.differences(), {})

    def test_the_users_own_edits_since_the_copy_still_reach_the_agent(self) -> None:
        self.sides.copy(["folder:Finance/Quant"], AI)
        self.sides.create(MINE, "Finance", "Drawdown", "The fall from the last peak.")
        self.sides.history.past.pop()
        self.sides.sync()
        (self.kb / "Finance/Drawdown.md").write_text((self.kb / "Finance/Drawdown.md").read_text() + "\n\nIn percent.")
        self.sides.undo()
        self.sides.sync()
        self.assertIn("In percent.", (self.agent_kb / "Finance/Drawdown.md").read_text())
        self.assertTrue((self.agent_kb / "Finance/Methods/Kelly.md").exists() and (self.kb / KELLY).exists())

    def test_a_note_the_user_added_to_a_taken_folder_stays_on_both_sides(self) -> None:
        self.sides.copy(["folder:Finance/Quant"], AI)
        (self.kb / "Finance/Methods/Bayes.md").write_text("Update a belief.")
        self.sides.sync()
        self.sides.undo()
        self.sides.sync()
        self.assertEqual((self.kb / "Finance/Quant/Bayes.md").read_text(), "Update a belief.")
        self.assertIn("Update a belief.", (self.agent_kb / "Finance/Methods/Bayes.md").read_text())
        self.assertEqual(self.differences()["Finance/Quant"], {"name": AI})

    def test_an_undo_that_stops_leaves_the_last_shared_version(self) -> None:
        self.sides.copy([self.key(KELLY)], AI)
        self.sides.sync()
        self.rewrite(self.kb, KELLY, "From your edge.", "From an edge.")
        shared_commit = self.sides._base_commit()
        with self.assertRaises(kb.Changed):
            self.sides.undo()
        self.assertEqual(self.sides._base_commit(), shared_commit)
        self.sides.sync()
        self.assertIn("From an edge.", (self.agent_kb / "Finance/Methods/Kelly.md").read_text())

    def test_it_works_while_the_agent_writes(self) -> None:
        self.sides.copy_all()
        self.sides.sync()
        (self.agent_kb / "Leverage.md").write_text("The agent is writing.")
        run_git(self.agent_kb, "add", "-A")
        (self.agent_kb / "Draft.md").write_text("A draft of the agent.")
        self.sides.undo()
        self.assertEqual((self.agent_kb / "Leverage.md").read_text(), "The agent is writing.")
        self.assertEqual(run_git(self.agent_kb, "status", "--porcelain").splitlines(), ["M  Leverage.md", "?? Draft.md"])
        self.assertIn("Finance/Quant", self.differences())

    def test_a_new_note_of_the_agent_takes_its_id_with_the_copy(self) -> None:
        (self.agent_kb / "Fermi.md").write_text("Estimate in steps.")
        self.commit_agent()
        differences = self.differences()
        self.sides.copy([self.key("Fermi.md", AI)], AI)
        self.assertNotIn("Fermi.md", self.differences())
        self.assertTrue(note_text.id_of("Fermi.md", (self.kb / "Fermi.md").read_text()))
        self.sides.sync()
        self.assertNotIn("Fermi.md", self.differences())
        self.assertEqual((self.kb / "Fermi.md").read_text(), (self.agent_kb / "Fermi.md").read_text())
        self.sides.undo()
        self.assertEqual(self.differences(), differences)

    def test_the_undo_of_an_own_edit_reaches_the_agent(self) -> None:
        self.sides.edit(self.key(SHARPE), MINE, "body", "Return per risk", "Return over volatility.")
        self.sides.sync()
        self.assertEqual(self.body(self.agent_kb, "Finance/Methods/Sharpe.md"), "Return per risk")
        self.sides.undo()
        self.sides.sync()
        self.assertEqual(self.body(self.agent_kb, "Finance/Methods/Sharpe.md"), "Return over volatility.")


class KeepingPages(TwoSides):
    def setUp(self) -> None:
        super().setUp()
        self.page = self.root / page_data.PAGES / "plan" / "checkout.html"
        page_data.write(self.page, "comments", "c1", "set", {"text": "Why now?", "at": "2026-12-25"})
        page_data.remember_project(self.root)

    def test_a_page_kept_in_the_kb_brings_its_comments(self) -> None:
        note_id = self.sides.keep_page(self.root, "plan/checkout.html", "Finance")["note"]
        kept_page = self.kb / "Finance/Ship the new checkout.html"
        self.assertFalse(self.page.exists())
        self.assertEqual(page_data.kept_id(self.root, "plan/checkout.html"), note_id)
        self.assertEqual(page_data.page_file(self.root, f"@kb/{note_id}.html"), kept_page)
        self.assertEqual(page_data.read(kept_page)["comments"]["c1"]["text"], "Why now?")
        self.assertTrue(self.sides.note(note_id)[MINE]["is_page"])
        self.sides.place(note_id, MINE, name="Checkout plan")
        [thread] = page_data.comment_threads()
        self.assertEqual(thread["page"], str(self.kb / "Finance/Checkout plan.html"))

    def test_the_undo_gives_the_page_back_to_its_project(self) -> None:
        self.sides.keep_page(self.root, "plan/checkout.html", "Finance")
        self.sides.undo()
        self.assertEqual(page_data.read(self.page)["comments"]["c1"]["text"], "Why now?")
        self.assertEqual(list(self.kb.rglob("*.html")), [])

    def test_a_page_of_another_project_has_its_address(self) -> None:
        self.assertEqual(page_data.projects(), [self.root])
        address = f"@{page_data.project_id(self.root)}/plan/checkout.html"
        self.assertEqual(page_data.page_file(self.kb, address), self.page)
        self.assertIsNone(page_data.page_file(self.kb, address.replace("plan/", "../../../")))


if __name__ == "__main__":
    unittest.main()
