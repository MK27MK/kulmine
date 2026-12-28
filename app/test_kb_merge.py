"""The user's notes reach the agent's version note by note, and each note keeps its id. Run with `python3 -m unittest`."""

from __future__ import annotations

import itertools
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_copy  # noqa: E402
import kb  # noqa: E402
import kb_ids  # noqa: E402
import kb_merge  # noqa: E402
import kb_version  # noqa: E402
import note_text  # noqa: E402
from test_ai_copy import KBWithGit, run_git  # noqa: E402

SHARPE = "Finance/Quant/Sharpe ratio.md"


class NoteText(unittest.TestCase):
    NOTE = '---\ntags:\n  - finance\nsummary: "Return: over risk"\naliases: [SR]\n---\n# Sharpe\nSee [[Volatility]].'

    def test_an_id_leaves_the_rest_of_the_note_as_it_was(self) -> None:
        note_with_id = note_text.with_id("Sharpe.md", self.NOTE, "k7f3m2q9x4ab")
        self.assertEqual(note_with_id, self.NOTE.replace("---\n", "---\nid: k7f3m2q9x4ab\n", 1))
        self.assertEqual(note_text.id_of("Sharpe.md", note_with_id), "k7f3m2q9x4ab")
        self.assertEqual(note_text.with_id("Plain.md", "Text.", "k7f3m2q9x4ab"), "---\nid: k7f3m2q9x4ab\n---\nText.")

    def test_an_html_page_carries_its_id_in_its_head(self) -> None:
        page = "<!doctype html>\n<html><head>\n<title>Plan</title></head><body>Ship &amp; learn<script>x</script></body></html>"
        note_with_id = note_text.with_id("Plan.html", page, "k7f3m2q9x4ab")
        self.assertIn('<head>\n<meta name="kulmine:id" content="k7f3m2q9x4ab">\n<title>', note_with_id)
        self.assertEqual(note_text.id_of("Plan.html", note_with_id), "k7f3m2q9x4ab")
        self.assertEqual(note_text.part_of("Plan.html", note_with_id, "body"), page)
        self.assertEqual(note_text.words_of_html(note_with_id), "Plan Ship & learn")

    def test_a_part_changes_alone(self) -> None:
        with_summary = note_text.with_part("Sharpe.md", self.NOTE, "summary", 'Return "per" risk')
        self.assertEqual(note_text.part_of("Sharpe.md", with_summary, "summary"), 'Return "per" risk')
        self.assertEqual(with_summary.replace('summary: "Return \\"per\\" risk"', 'summary: "Return: over risk"'), self.NOTE)
        self.assertEqual(note_text.with_part("Sharpe.md", self.NOTE, "aliases", ["SR"]), self.NOTE)
        self.assertEqual(note_text.part_of("Sharpe.md", self.NOTE, "properties"), "tags:\n  - finance")
        with self.assertRaises(kb.Invalid):
            note_text.with_part("Sharpe.md", self.NOTE, "properties", "a line without a name")

    def test_links_inside_code_stay_as_written(self) -> None:
        text = "[[Old#Risk|the risk]] ![](Old%20chart.png) `[[Old]]`\n```\n[[Old]]\n```\n[web](https://x.y/Old)"
        name_by_name = {"Old": "New", "Old chart.png": "New chart.png"}
        self.assertEqual(note_text.rewritten_links(text, name_by_name.get),
                         "[[New#Risk|the risk]] ![](New%20chart.png) `[[Old]]`\n```\n[[Old]]\n```\n[web](https://x.y/Old)")

    def test_the_links_inside_html_follow_a_rename(self) -> None:
        note_html = ('<p align="center">\n  <img alt="Old chart.png" width="9"\n       src="Old%20chart.png">\n</p>\n<A class=x '
                     'HREF=\'Old.md#Risk\'>Old</A> <img src="https://x.y/Old.png"> `<img src="Old.md">` <span data-src="Old.md">')
        name_by_name = {"Old.md": "New", "Old chart.png": "Art/New chart.png"}
        self.assertEqual(note_text.link_targets(note_html), ["Old chart.png", "Old.md"])
        self.assertEqual(note_text.rewritten_links(note_html, name_by_name.get),
                         note_html.replace("Old%20chart.png", "Art/New%20chart.png").replace("'Old.md#Risk'", "'New.md#Risk'"))


class MergedLines(unittest.TestCase):
    def assert_merged(self, base: str, user: str, agent: str, expected: str) -> None:
        self.assertEqual(kb_merge.merged_lines(base, user, agent), expected)

    def test_lines_added_beside_a_changed_line_stay(self) -> None:
        self.assert_merged("Intro\nLast", "Intro\nLast one", "Intro\nLast\nFrom disk", "Intro\nLast one\nFrom disk")
        self.assert_merged("First\nEnd", "First one\nEnd", "From disk\nFirst\nEnd", "From disk\nFirst one\nEnd")
        self.assert_merged("Intro\nLast", "Intro\nLast\nTyped", "Intro\nLast, changed", "Intro\nLast, changed\nTyped")

    def test_lines_both_sides_added_in_one_place_stay(self) -> None:
        self.assert_merged("Intro", "Intro\nTyped", "Intro\nFrom disk", "Intro\nTyped\nFrom disk")
        self.assert_merged("", "Typed", "From disk", "Typed\nFrom disk")
        self.assert_merged("Intro", "Intro\nSame", "Intro\nSame\nMore", "Intro\nSame\nMore")

    def test_the_users_line_wins_where_both_changed_it(self) -> None:
        self.assert_merged("Intro\nLast", "Intro\nMine", "Intro\nTheirs", "Intro\nMine")
        self.assert_merged("Intro\nLast\nEnd", "Intro\nEnd", "Intro\nTheirs\nEnd", "Intro\nEnd")


    def test_typing_joins_an_edit_of_the_same_line_word_by_word(self) -> None:
        for base, typed, on_disk, expected in (
                ("One\nMiddle line.\nEnd", "One\nMiddle line. typed\nEnd", "One\nCentral line.\nEnd", "One\nCentral line. typed\nEnd"),
                ("A red  car", "A red  car, new", "A blue  car", "A blue  car, new"),
                ("A red car", "A green car", "A blue car", "A green car"),
                ("A red car\n\nEnd", "A red car, new\n\nEnd", "A blue car\nMore\n\nEnd", "A blue car, new\nMore\n\nEnd")):
            self.assertEqual(kb_merge.merged_typing(base, typed, on_disk), expected)


class FolderByFolder(unittest.TestCase):
    """The folders each side renames or moves, on versions held in memory: each path with the name of its note."""

    SHARED = {"Finance/Fees.md": "Fees", "Finance/Tax.md": "Tax", "Finance/Loans.md": "Loans",
              "Finance/Quant/Kelly.md": "Kelly", "Finance/Quant/Sharpe.md": "Sharpe", "Trading/Orders.md": "Orders",
              "Trading/Spread.md": "Spread"}

    @staticmethod
    def after(note_by_path: dict[str, str], *moves: tuple[str, str]) -> dict[str, str]:
        for old, new in moves:
            note_by_path = {new + path[len(old):] if kb_version.is_under(path, old) else path: note
                            for path, note in note_by_path.items()}
        return note_by_path

    @staticmethod
    def version(note_by_path: dict[str, str]) -> kb_version.Version:
        content_by_note = {note: f"---\nid: {note}\n---\nAbout {note}.".encode() for note in note_by_path.values()}
        content_by_blob = {kb_version.blob_id(content): content for content in content_by_note.values()}
        return kb_version.Version(
            {path: kb_version.File(kb_version.REGULAR_FILE, kb_version.blob_id(content_by_note[note]))
             for path, note in note_by_path.items()}, lambda blobs: {blob: content_by_blob[blob] for blob in blobs})

    def merged(self, shared: dict[str, str], user: dict[str, str], agent: dict[str, str]) -> dict[str, str]:
        versions = [self.version(paths) for paths in (shared, user, agent)]
        note_by_blob = {version.files[path].blob: note for version, paths in zip(versions, (shared, user, agent))
                        for path, note in paths.items()}
        return {path: note_by_blob[file.blob] for path, file in kb_merge.merged(*versions).files.items()}

    def assert_moved(self, one: dict[str, str], other: dict[str, str], new_folder_by_folder: dict[str, str]) -> None:
        """The folders that moved between the two versions, the same ones seen from either."""
        versions = self.version(one), self.version(other)
        for (left, right), expected in ((versions, new_folder_by_folder),
                                        (versions[::-1], {new: old for old, new in new_folder_by_folder.items()})):
            self.assertEqual(kb_version.matched_folders(left, right, kb_version.paired(left, right)), expected)

    def test_a_note_filed_among_the_procedures_leaves_its_folder_in_place(self) -> None:
        for second_note in ({}, {"Logo/Kinds.md": "Kinds"}):
            shared_notes = {"Logo/Procedure.md": "Procedure", **second_note}
            agent_notes = self.after(shared_notes, ("Logo/Procedure.md", "meta-task/draw a logo.md"), ("Logo/Kinds.md", "Kinds.md"))
            with self.subTest(second_note=second_note):
                self.assert_moved(shared_notes, agent_notes, {})
                user_notes = {**shared_notes, "Logo/Clients.md": "Clients"}
                self.assertEqual(self.merged(shared_notes, user_notes, agent_notes), {**agent_notes, "Logo/Clients.md": "Clients"})

    def test_a_subfolder_that_moved_alone_says_nothing_about_the_folder_it_left(self) -> None:
        for n_of_notes, n_of_notes_in_subfolder, others in itertools.product((1, 2, 3), (1, 2, 3, 9), ({}, {"Mind/Memory.md": "Memory"})):
            for subfolder in ("Deep", "Deep/Work"):
                shared = {**{f"Library/{number}.md": f"Note {number}" for number in range(n_of_notes)},
                          **{f"Library/{subfolder}/{number}.md": f"Deep {number}" for number in range(n_of_notes_in_subfolder)}, **others}
                changed = self.after(shared, ("Library/Deep", "Mind/Deep"), ("Library", "Books"))
                with self.subTest(n_of_notes=n_of_notes, subfolder=subfolder, n_in_subfolder=n_of_notes_in_subfolder, others=others):
                    self.assert_moved(shared, changed, {"Library": "Books", "Library/Deep": "Mind/Deep"})

    def test_a_folder_inside_a_moved_subfolder_moves_alone_too(self) -> None:
        shared = {**self.SHARED, **{f"Finance/Quant/Models/{number}.md": f"Model {number}" for number in range(9)}}
        moves = {"Finance/Quant/Models": "Trading/Models", "Finance/Quant": "Mind/Quant", "Finance": "Money"}
        self.assert_moved(shared, self.after(shared, *moves.items()), moves)

    def test_a_split_folder_is_the_one_that_leaves_the_fewest_files_to_move(self) -> None:
        for moves, new_folder_by_folder in [
                ([("Finance/Fees.md", "Costs/Fees.md"), ("Finance/Tax.md", "Trading/Tax.md"), ("Finance", "Money")],
                 {"Finance": "Money"}),
                ([("Trading/Orders.md", "Finance/Orders.md"), ("Trading", "Markets")], {"Trading": "Markets"}),
                ([("Trading/Orders.md", "Live/Orders.md"), ("Trading", "Mind/Trading")], {"Trading": "Mind/Trading"}),
                # Two equal halves: the first path wins, so the second one stays a move once the user takes the first.
                ([("Trading/Orders.md", "Live/Orders.md"), ("Trading/Spread.md", "Costs/Spread.md")], {"Trading": "Costs"}),
                ([("Trading", "Finance")], {}), ([("Finance/Quant", "Finance")], {})]:
            with self.subTest(moves=moves):
                self.assert_moved(self.SHARED, self.after(self.SHARED, *moves), new_folder_by_folder)

    def test_the_changes_of_both_sides_to_one_folder_all_stay(self) -> None:
        for one_side, other_side, both in [
                ([("Finance", "Money")], [("Finance/Quant", "Mind/Quant")], [("Finance/Quant", "Mind/Quant"), ("Finance", "Money")]),
                ([("Finance", "Money")], [("Finance/Quant", "Mind/Quant"), ("Finance", "Money")],
                 [("Finance/Quant", "Mind/Quant"), ("Finance", "Money")]),
                ([("Trading", "Markets")], [("Finance/Quant", "Trading/Quant")],
                 [("Finance/Quant", "Trading/Quant"), ("Trading", "Markets")]),
                ([("Trading", "Markets")], [("Finance/Quant", "Trading")], [("Finance/Quant", "Trading"), ("Trading", "Markets")]),
                ([("Finance/Quant", "Finance/Methods")], [("Finance/Quant", "Trading/Quant")], [("Finance/Quant", "Trading/Methods")]),
                ([("Finance/Quant", "Finance/Methods")], [("Finance", "Trading/Finance")],
                 [("Finance/Quant", "Finance/Methods"), ("Finance", "Trading/Finance")])]:
            one, other, expected = (self.after(self.SHARED, *moves) for moves in (one_side, other_side, both))
            with self.subTest(one_side=one_side, other_side=other_side):
                self.assertEqual(self.merged(self.SHARED, one, other), expected)
                self.assertEqual(self.merged(self.SHARED, other, one), expected)

    def test_a_large_subfolder_stays_where_one_side_moved_it_when_the_other_renames_its_folder(self) -> None:
        shared = {**self.SHARED, **{f"Finance/Quant/{number}.md": f"Model {number}" for number in range(9)}}
        move, rename = ("Finance/Quant", "Trading/Quant"), ("Finance", "Money")
        expected = self.after(shared, move, rename)
        for one, other in ((self.after(shared, move), self.after(shared, rename)), (expected, self.after(shared, rename))):
            self.assertEqual(self.merged(shared, one, other), expected)
            self.assertEqual(self.merged(shared, other, one), expected)

    def test_the_users_change_wins_where_the_two_exclude_each_other(self) -> None:
        for user_move, agent_move in [(("Finance", "Trading/Finance"), ("Trading", "Finance/Trading")),
                                      (("Trading", "Markets"), ("Trading", "Orders")),
                                      (("Finance/Quant", "Mind/Quant"), ("Finance/Quant", "Trading/Quant"))]:
            with self.subTest(user_move=user_move):
                user, agent = self.after(self.SHARED, user_move), self.after(self.SHARED, agent_move)
                self.assertEqual(self.merged(self.SHARED, user, agent), user)

    def test_a_new_note_goes_where_the_notes_of_its_folder_go(self) -> None:
        user = {**self.after(self.SHARED, ("Finance", "Money")), "Money/Quant/Bayes.md": "Bayes"}
        agent = {**self.after(self.SHARED, ("Finance/Quant", "Mind/Quant"), ("Finance", "Wealth")), "Wealth/Rent.md": "Rent"}
        expected = {**self.after(self.SHARED, ("Finance/Quant", "Mind/Quant"), ("Finance", "Money")),
                    "Mind/Quant/Bayes.md": "Bayes", "Money/Rent.md": "Rent"}
        self.assertEqual(self.merged(self.SHARED, user, agent), expected)

    def test_a_new_note_follows_a_folder_that_lost_most_of_its_notes(self) -> None:
        for new_place in ("Trading", "Mind"):
            agent = self.after(self.SHARED, ("Finance/Quant", f"{new_place}/Quant"),
                               ("Finance/Loans.md", f"{new_place}/Loans.md"), ("Finance", "Money"))
            with self.subTest(new_place=new_place):
                self.assertEqual(self.merged(self.SHARED, {**self.SHARED, "Finance/Rent.md": "Rent"}, agent),
                                 {**agent, "Money/Rent.md": "Rent"})

    def test_a_new_note_stays_in_a_folder_whose_only_subfolder_left(self) -> None:
        shared = {"Library/Deep/Work.md": "Work", "Mind/Memory.md": "Memory"}
        agent = self.after(shared, ("Library/Deep", "Mind/Deep"))
        self.assertEqual(self.merged(shared, {**shared, "Library/Rent.md": "Rent"}, agent), {**agent, "Library/Rent.md": "Rent"})

    def test_a_change_of_one_side_alone_arrives_as_it_is(self) -> None:
        # `Money/Quant` is a new folder: most notes of `Finance/Quant` joined `Trading`.
        changed = {"Money/Fees.md": "Fees", "Money/Tax.md": "Tax", "Money/Loans.md": "Loans",
                   "Money/Quant/Kelly.md": "Kelly", "Trading/Sharpe.md": "Sharpe", "Trading/Edge.md": "Edge",
                   "Trading/Orders.md": "Orders", "Trading/Spread.md": "Spread"}
        shared = {**self.SHARED, "Finance/Quant/Edge.md": "Edge"}
        self.assertEqual(self.merged(shared, changed, shared), changed)
        self.assertEqual(self.merged(shared, shared, changed), changed)


class NoteByNote(KBWithGit):
    def setUp(self) -> None:
        super().setUp()
        self.write(self.kb, "Finance/Volatility.md", "Spread of returns, the risk in [[Sharpe ratio]].")
        self.write(self.kb, "Finance/Quant/Kelly.md", "Bet sizing.\n\nFrom the edge.\n\nAnd the odds.")
        self.commit(self.kb, "More notes")

    def write(self, folder: Path, note: str, text: str) -> None:
        (folder / note).parent.mkdir(parents=True, exist_ok=True)
        (folder / note).write_text(text)

    def commit(self, folder: Path, subject: str) -> None:
        run_git(folder, "add", "-A")
        run_git(folder, "commit", "-q", "-m", subject)

    def move(self, folder: Path, source: str, destination: str) -> None:
        (folder / destination).parent.mkdir(parents=True, exist_ok=True)
        run_git(folder, "mv", source, destination)
        self.commit(folder, f"Move {source}")

    def opened(self) -> Path:
        return Path(ai_copy.open_copy(self.kb)["copy"])

    def notes_of(self, folder: Path) -> list[str]:
        return sorted(str(note.relative_to(folder)) for note in folder.rglob("*.md") if ".kulmine" not in note.parts)

    def id_at(self, folder: Path, note: str) -> str:
        return note_text.id_of(note, (folder / note).read_text())

    def test_the_ids_go_in_one_commit_and_the_unsaved_edits_stay_unsaved(self) -> None:
        agent_kb = self.opened()
        self.ai_commit(agent_kb, "lessons/Leverage.md", "Size before you lever.", "Learn about leverage")
        self.ai_commit(agent_kb, SHARPE, "---\nsummary: Risk-adjusted return.\n---\nReturn over volatility.", "Index")
        (self.kb / "Finance/Volatility.md").write_text("Spread of returns, edited.")
        self.write(self.kb, "Finance/Draft.md", "A draft.")
        head_before = run_git(self.kb, "rev-parse", "HEAD").strip()
        id_summary = kb_ids.give_ids(self.kb)
        self.assertEqual(id_summary["n_of_notes"], 4)
        self.assertEqual(run_git(self.kb, "rev-parse", "HEAD~1").strip(), head_before)
        added = [line for line in run_git(self.kb, "show", "--format=", "-U0", "HEAD").splitlines()
                 if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
        self.assertEqual({line[:4] for line in added if line not in ("+---", "-Return over volatility.",
                                                                     "+Return over volatility.")}, {"+id:"})
        self.assertEqual(sorted(run_git(self.kb, "status", "--porcelain").splitlines()),
                         [" M Finance/Volatility.md", "?? Finance/Draft.md"])
        for note in self.notes_of(self.kb):
            self.assertTrue(note_text.OWN_ID.fullmatch(self.id_at(self.kb, note)), note)
            self.assertEqual(self.id_at(self.kb, note), self.id_at(agent_kb, note), note)
        self.assertIn("summary: Risk-adjusted return.", (agent_kb / SHARPE).read_text())
        self.assertTrue(self.id_at(agent_kb, "lessons/Leverage.md"))
        self.assertEqual(ai_copy.agent_notes(self.kb), {"lessons/Leverage.md"})
        self.assertEqual(kb_ids.give_ids(self.kb)["n_of_notes"], 0)
        run_git(self.kb, "stash", "-q", "-u")
        run_git(self.kb, "revert", "--no-edit", "HEAD")
        self.assertEqual(self.id_at(self.kb, SHARPE), "")

    def test_the_private_folders_get_no_id(self) -> None:
        self.write(self.kb, "Health/Checkup.md", "Blood pressure readings.")
        self.commit(self.kb, "Health")
        kb.save_excluded(self.kb, ["Health"])
        kb_ids.give_ids(self.kb)
        self.assertEqual((self.kb / "Health/Checkup.md").read_text(), "Blood pressure readings.")
        self.assertEqual(run_git(self.kb, "show", "ai:Health/Checkup.md"), "Blood pressure readings.")

    def test_a_note_each_side_renamed_and_edited_stays_one_note(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.move(agent_kb, "Finance/Quant/Kelly.md", "Finance/Sizing/Kelly.md")
        agent_text = (agent_kb / "Finance/Sizing/Kelly.md").read_text()
        self.ai_commit(agent_kb, "Finance/Sizing/Kelly.md", agent_text.replace("And the odds.", "And the payoff odds."), "Precise")
        self.move(self.kb, "Finance/Quant/Kelly.md", "Finance/Quant/Kelly criterion.md")
        user_text = (self.kb / "Finance/Quant/Kelly criterion.md").read_text()
        (self.kb / "Finance/Quant/Kelly criterion.md").write_text(user_text.replace("Bet sizing.", "Bet sizing, all of it."))
        self.opened()
        self.assertFalse((agent_kb / "Finance/Sizing/Kelly.md").exists())
        kelly_text = (agent_kb / "Finance/Sizing/Kelly criterion.md").read_text()
        self.assertIn("Bet sizing, all of it.", kelly_text)
        self.assertIn("And the payoff odds.", kelly_text)

    def test_the_links_follow_a_note_the_agent_renamed(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.move(agent_kb, SHARPE, "Finance/Quant/Sharpe.md")
        volatility_text = (agent_kb / "Finance/Volatility.md").read_text()
        self.ai_commit(agent_kb, "Finance/Volatility.md", volatility_text.replace("[[Sharpe ratio]]", "[[Sharpe]]"), "Follow the name")
        user_note = self.kb / "Finance/Volatility.md"
        user_note.write_text(user_note.read_text() + "\n\nThe [[Sharpe ratio|ratio]] divides by it.")
        self.write(self.kb, "Finance/Drawdown.md", "Read it beside the [[Sharpe ratio]].")
        self.opened()
        self.assertTrue((agent_kb / "Finance/Volatility.md").read_text().endswith(
            "the risk in [[Sharpe]].\n\nThe [[Sharpe|ratio]] divides by it."))
        self.assertIn("[[Sharpe]]", (agent_kb / "Finance/Drawdown.md").read_text())
        self.assertIn("[[Sharpe ratio]]", (self.kb / "Finance/Drawdown.md").read_text())

    def test_a_new_note_follows_the_folder_the_agent_renamed(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.move(agent_kb, "Finance/Quant", "Finance/Quantitative")
        self.write(self.kb, "Finance/Quant/Sortino.md", "Return over downside.")
        self.opened()
        self.assertEqual(self.notes_of(agent_kb), [
            "Finance/Quantitative/Kelly.md", "Finance/Quantitative/Sharpe ratio.md", "Finance/Quantitative/Sortino.md",
            "Finance/Volatility.md"])

    def test_a_folder_the_user_renamed_keeps_the_agents_notes_in_it(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.ai_commit(agent_kb, "Finance/Quant/Pitfalls.md", "It hides the tails.", "Learn")
        self.move(agent_kb, "Finance/Quant/Kelly.md", "Finance/Kelly.md")
        self.move(self.kb, "Finance", "Money")
        self.opened()
        self.assertEqual(self.notes_of(agent_kb), ["Money/Kelly.md", "Money/Quant/Pitfalls.md",
                                                   "Money/Quant/Sharpe ratio.md", "Money/Volatility.md"])

    def test_a_note_the_agent_deleted_returns_only_with_new_words_of_the_user(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        for note in ("Finance/Quant/Kelly.md", "Finance/Volatility.md"):
            run_git(agent_kb, "rm", "-q", note)
        self.commit(agent_kb, "Prune")
        self.move(self.kb, SHARPE, "Finance/Quant/Sharpe.md")
        volatility = self.kb / "Finance/Volatility.md"
        volatility.write_text(volatility.read_text().replace("[[Sharpe ratio]]", "[[Sharpe|Sharpe ratio]]"))
        (self.kb / "Finance/Quant/Kelly.md").write_text((self.kb / "Finance/Quant/Kelly.md").read_text() + "\n\nHalf of it.")
        self.opened()
        self.assertEqual(self.notes_of(agent_kb), ["Finance/Quant/Kelly.md", "Finance/Quant/Sharpe.md"])

    def test_a_note_copied_by_hand_gets_an_id_of_its_own(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.write(self.kb, "Finance/A copy.md", (self.kb / SHARPE).read_text())
        self.opened()
        self.assertNotEqual(self.id_at(agent_kb, "Finance/A copy.md"), self.id_at(agent_kb, SHARPE))
        self.assertEqual(self.id_at(self.kb, SHARPE), self.id_at(agent_kb, SHARPE))
        user, agent = kb_ids.disk_version(self.kb), kb_ids.agent_version(self.kb)
        self.assertEqual(kb_ids.missing_ids(user, agent), {"Finance/A copy.md": self.id_at(agent_kb, "Finance/A copy.md")})
        self.assertEqual(kb_ids.give_missing_ids(self.kb, user, agent), 0)
        import os  # noqa: PLC0415
        os.utime(self.kb / "Finance/A copy.md", (1, 1))
        self.assertEqual(kb_ids.give_missing_ids(self.kb, user, agent), 1)
        self.assertEqual(self.id_at(self.kb, "Finance/A copy.md"), self.id_at(agent_kb, "Finance/A copy.md"))

    def test_without_ids_a_renamed_note_is_known_by_its_lines(self) -> None:
        agent_kb = self.opened()
        self.ai_commit(agent_kb, "Finance/Quant/Kelly.md", "Bet sizing.\n\nFrom the edge.\n\nAnd the payoff odds.", "Edit")
        (self.kb / "Finance/Quant/Kelly.md").unlink()
        self.write(self.kb, "Finance/Criterion.md", "Bet sizing.\n\nFrom the edge.\n\nAnd the odds.\n\nOften halved.")
        self.opened()
        self.assertEqual(self.notes_of(agent_kb), ["Finance/Criterion.md", SHARPE, "Finance/Volatility.md"])
        self.assertIn("Often halved.", (agent_kb / "Finance/Criterion.md").read_text())

    def test_two_notes_that_meet_at_one_path_both_stay(self) -> None:
        kb_ids.give_ids(self.kb)
        agent_kb = self.opened()
        self.move(agent_kb, "Finance/Volatility.md", "Finance/Risk.md")
        self.move(self.kb, "Finance/Quant/Kelly.md", "Finance/Risk.md")
        self.opened()
        self.assertEqual(self.notes_of(agent_kb), [SHARPE, "Finance/Risk 2.md", "Finance/Risk.md"])
        self.assertIn("Bet sizing.", (agent_kb / "Finance/Risk.md").read_text())


if __name__ == "__main__":
    unittest.main()
