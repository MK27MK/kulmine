"""The user's comments on the notes of the knowledge base (KB): each comment follows its note, and the agent gets the comments
it may read. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import corrections  # noqa: E402
import kb  # noqa: E402
import kb_api  # noqa: E402
import kb_comments  # noqa: E402
import page_data  # noqa: E402
from kb_compare import AI, MINE  # noqa: E402
from test_kb_sides import KELLY, SHARPE, TwoSides  # noqa: E402
from test_note_html import browser, report_of  # noqa: E402

QUOTE = "Return over volatility"
SKILL_ID, SECOND_ID = "k7f3m2q9x4ab", "b8g4n3r2y5cd"


class Comments(TwoSides):
    def setUp(self) -> None:
        super().setUp()
        kb_api._sides_by_kb.clear()

    def send(self, operation: str, collection: str = "comments", **parameters: object) -> tuple[int, dict]:
        return self.post("/api/kb/comments", {"collection": collection, "operation": operation, **parameters})

    def comment(self, path: str = SHARPE, side: str = MINE, **parts: object) -> str:
        """Comment on a note and return the comment's id."""
        known_ids = self.comments().keys()
        status, reply = self.send("add", doc={"kind": "selection", "side": side, "path": path, "quote": QUOTE, "nth": 0, "text": "Why?",
                                              "at": "2026-12-29T10:00:00Z", **parts})
        self.assertEqual(status, 200, reply)
        [comment_id] = reply["collections"]["comments"].keys() - known_ids
        return comment_id

    def comments(self) -> dict[str, dict]:
        return json.loads(self.get("/api/kb/comments")[1])["collections"]["comments"]

    def change(self, operation: str, **parameters: object) -> None:
        status, reply = self.post("/api/kb/change", {"operation": operation, **parameters})
        self.assertEqual(status, 200, reply)

    def waiting(self) -> list[dict]:
        return corrections.corrections(corrections.scope_of(self.root), is_waiting_only=True)

    def test_the_agent_gets_the_note_the_words_and_the_thread_and_answers_there(self) -> None:
        comment_id = self.comment(nth=1)
        on_ai = self.comment(side=AI)
        self.assertEqual({correction["id"]: correction["place"] for correction in self.waiting()},
                         {f"note:{comment_id}": str(self.kb / SHARPE), f"note:{on_ai}": str(self.agent_kb / SHARPE)})
        on_mine = next(correction for correction in self.waiting() if correction["id"] == f"note:{comment_id}")
        self.assertEqual((on_mine["quote"], on_mine["occurrence"], [turn["text"] for turn in on_mine["thread"]]), (QUOTE, 2, ["Why?"]))
        corrections.answer(self.root, on_mine["id"], "The risk.")
        self.assertEqual([correction["id"] for correction in self.waiting()], [f"note:{on_ai}"])
        [reply] = json.loads(self.get("/api/kb/comments")[1])["collections"]["replies"].values()
        self.assertEqual((reply["comment"], reply["role"], reply["text"]), (comment_id, "agent", "The risk."))
        self.assertEqual(self.send("take_back", id=comment_id)[0], 400)

    def test_no_repository_gets_a_comment(self) -> None:
        self.comment()
        self.assertIn(QUOTE, (page_data.HOME / kb_comments.STORE).read_text())
        for folder in (self.kb, self.agent_kb, self.root):
            status = subprocess.run(["git", "-C", str(folder), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
            self.assertNotIn("comment", status)
            self.assertFalse([file for file in folder.rglob("*") if file.is_file() and "Why?" in file.read_text(errors="replace")])

    def test_a_comment_follows_its_note_in_the_app_and_outside(self) -> None:
        comment_id = self.comment()
        self.change("place", key=self.key(SHARPE), side=MINE, name="Sharpe")
        self.change("place", key="folder:Finance", side=MINE, name="Markets")
        self.assertEqual(self.comments()[comment_id]["path"], "Markets/Quant/Sharpe.md")
        (self.kb / "Markets/Quant/Sharpe.md").rename(self.kb / "Ratio.md")
        self.assertEqual(self.comments()[comment_id]["path"], "Ratio.md")
        self.assertEqual(self.waiting()[0]["place"], str(self.kb / "Ratio.md"))

    def test_a_comment_on_a_note_without_an_id_follows_the_moves_of_the_app(self) -> None:
        (self.kb / "Finance/Draft.md").write_text("Return over volatility, a draft.")
        comment_id = self.comment("Finance/Draft.md")
        self.assertEqual(self.comments()[comment_id]["note"], "")
        self.change("place", key="path:Finance/Draft.md", side=MINE, folder="Finance/Quant")
        self.assertEqual(self.comments()[comment_id]["path"], "Finance/Quant/Draft.md")
        self.change("undo")
        self.assertEqual(self.comments()[comment_id]["path"], "Finance/Draft.md")
        self.change("redo")
        self.assertEqual(self.comments()[comment_id]["path"], "Finance/Quant/Draft.md")
        draft = self.kb / "Finance/Quant/Draft.md"
        draft.write_text(f"---\nid: k7f3m2q9x4ab\n---\n{draft.read_text()}")
        self.assertEqual(self.comments()[comment_id]["note"], "k7f3m2q9x4ab")

    def comment_under_second_id(self) -> tuple[str, Path]:
        """A comment on a skill of the agent's with two ids, stored under the second one as an older kulmine did, and the
        skill's folder."""
        folder = self.agent_kb / "skills/selling"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nid: {SECOND_ID}\nname: selling\ndescription: Use when selling.\nmetadata:\n"
                                         f"  id: {SKILL_ID}\n---\n{QUOTE}.\n")
        comment_id = self.comment("skills/selling/SKILL.md", AI)
        with page_data.changed_json(kb_comments.STORE) as stored:
            for collections in stored.values():
                collections["comments"][comment_id]["note"] = SECOND_ID
        return comment_id, folder

    def place(self, comment_id: str) -> tuple[str, str, bool]:
        comment = self.comments()[comment_id]
        return comment["path"], comment["note"], comment["is_gone"]

    def test_a_comment_kept_under_the_second_id_of_a_skill_takes_its_own(self) -> None:
        comment_id, _ = self.comment_under_second_id()
        self.assertEqual(self.place(comment_id), ("skills/selling/SKILL.md", SKILL_ID, False))

    def test_a_comment_kept_under_the_second_id_follows_a_skill_renamed_outside_the_app(self) -> None:
        comment_id, folder = self.comment_under_second_id()
        folder.rename(folder.with_name("trading"))
        self.assertEqual([correction["place"] for correction in self.waiting()], [str(self.agent_kb / "skills/trading/SKILL.md")])
        self.assertEqual(self.place(comment_id), ("skills/trading/SKILL.md", SKILL_ID, False))

    def test_the_note_whose_own_id_it_is_comes_before_a_skill_with_it_as_second_id(self) -> None:
        comment_id, folder = self.comment_under_second_id()
        folder.rename(folder.with_name("trading"))
        (self.agent_kb / "Owner.md").write_text(f"---\nid: {SECOND_ID}\n---\n{QUOTE}.\n")
        self.assertEqual(self.place(comment_id), ("Owner.md", SECOND_ID, False))

    def test_a_deleted_note_keeps_its_comments_for_the_undo(self) -> None:
        unanswered, answered = self.comment(), self.comment()
        kb_comments.answer(answered, "The risk.")
        self.send("add", "replies", doc={"comment": answered, "role": "user", "text": "Which?", "at": "9999"})
        self.change("delete", key=self.key(SHARPE), side=MINE)
        self.assertEqual({comment_id: (comment["is_gone"], comment["is_closed"]) for comment_id, comment in self.comments().items()},
                         {unanswered: (True, True), answered: (True, False)})
        self.assertEqual([(correction["id"], correction["is_deleted"]) for correction in self.waiting()], [(f"note:{answered}", True)])
        self.change("undo")
        self.assertEqual([comment["is_gone"] for comment in self.comments().values()], [False, False])
        self.assertEqual(len(self.waiting()), 2)

    def test_the_agent_gets_no_comment_on_a_private_note(self) -> None:
        self.comment()
        kb.save_excluded(self.kb, ["Finance/Quant"])
        self.assertEqual([(comment["is_private"], comment["is_closed"]) for comment in self.comments().values()], [(True, True)])
        self.assertEqual(self.waiting(), [])
        self.assertEqual(corrections.corrections(corrections.scope_of(self.root), is_every_one=True), [])
        doc = {"side": MINE, "path": KELLY, "quote": "edge", "text": "Why?"}
        self.assertIn("private", self.send("add", doc=doc)[1]["error"])

    def test_a_comment_needs_a_note_of_the_kb(self) -> None:
        for parts in ({"path": "Finance/Gone.md"}, {"path": "../shop/README.md"}, {"path": ".kulmine/excluded.json"}, {"side": "theirs"}, {"path": None}):
            with self.subTest(parts):
                self.assertEqual(self.send("add", doc={"side": MINE, "path": SHARPE, "quote": QUOTE, "text": "Why?", **parts})[0], 400)
        self.assertEqual(self.send("add", "passwords", doc={})[0], 400)
        self.assertEqual(self.comments(), {})

    def test_the_undo_of_a_deletion_puts_back_the_comment_as_the_user_wrote_it(self) -> None:
        comment_id = self.comment()
        stored = kb_comments.stored_collections(self.kb)["comments"][comment_id]
        sent_back = {**self.comments()[comment_id], "place": "Sharpe ratio in My KB"}
        self.send("delete", id=comment_id)
        self.assertEqual(self.comments(), {})
        self.send("set", id=comment_id, doc=sent_back)
        self.assertEqual(kb_comments.stored_collections(self.kb)["comments"], {comment_id: stored})


SCREEN = """<!doctype html><meta charset="utf-8"><title>Note</title><div id="lines"></div><pre id="report"></pre>
<script type="module">
import {closestPlace, placeOf, wordsAt} from "/note_passages.js";
import {mergeLines} from "/note_changes.js";
import {create, drawnRanges, keepPlace, placedText, plainLines, sourceRange} from "/note_lines.js";
const report = {};
STEPS
document.querySelector("#report").textContent = JSON.stringify(report);
</script>"""


@unittest.skipUnless(browser(), "a headless Chrome reads the page")
class Passages(unittest.TestCase):
    def report(self, steps: str) -> dict:
        script_by_path = {f"/{script.name}": ("text/javascript", script.read_bytes()) for script in HERE.glob("*.js")}
        return report_of({"/": ("text/html", SCREEN.replace("STEPS", steps).encode()), **script_by_path})

    def test_the_words_of_a_passage_lead_back_to_its_place(self) -> None:
        report = self.report("""
            const source = "The **ratio** (S) grows.\\n\\nA ratio, a  ratio and\\na ratio.";
            const from = source.lastIndexOf("a ratio"), words = wordsAt(source, from - 1, source.length);
            report.words = words;
            report.isSamePlace = placeOf(source, words).from === from;
            report.marks = wordsAt(source, 4, 17);
            report.blank = wordsAt(source, 24, 26);
            report.reflowed = placeOf("A ratio, a ratio\\nand a ratio.", {quote: "a  ratio and\\na", nth: 0});
            report.fewer = placeOf("Only a ratio.", {quote: "a ratio", nth: 3});
            report.gone = placeOf(source, {quote: "variance", nth: 0});""")
        self.assertEqual(report, {"words": {"quote": "a ratio.", "nth": 0}, "isSamePlace": True, "marks": {"quote": "**ratio** (S)", "nth": 0},
                                  "blank": None, "reflowed": {"from": 9, "to": 22}, "fewer": {"from": 5, "to": 12}, "gone": None})

    def test_an_edited_passage_leads_to_the_line_with_most_of_its_words(self) -> None:
        report = self.report("""
            const source = "# Risk\\n\\nReturns vary.\\n\\nThe ratio divides the average excess return by the volatility of the fund.\\n";
            const {from, to} = closestPlace(source, "The ratio divides the excess return by the volatility of a fund");
            report.line = source.slice(from, to);
            report.unrelated = closestPlace(source, "Nothing in this note has any of these eight other words");""")
        self.assertEqual(report, {"line": "The ratio divides the average excess return by the volatility of the fund.", "unrelated": None})

    def test_a_place_in_the_source_leads_to_the_drawn_words_and_back(self) -> None:
        report = self.report("""
            const line = create("div", ""), formula = create("span", ""), removed = create("div", "k-gone");
            formula.append("S=r");
            keepPlace(formula, {from: 6, to: 11});
            line.append(placedText("Ratio ", 0), formula, placedText(" grows", 11));
            removed.append(placedText("An old line", 0));
            document.querySelector("#lines").append(line, removed);
            report.drawn = drawnRanges(line, {from: 2, to: 14}).map(String);
            report.outside = drawnRanges(line, {from: 40, to: 50}).map(String);
            const range = drawnRanges(line, {from: 12, to: 15})[0];
            report.source = sourceRange(range, line);
            const old = drawnRanges(removed, {from: 3, to: 6}, {isAbsentIncluded: true})[0];
            report.old = [String(old), sourceRange(old, removed), sourceRange(old, removed, {isAbsentIncluded: true})];""")
        self.assertEqual(report, {"drawn": ["tio ", "S=r", " gr"], "outside": [], "source": {"from": 12, "to": 15},
                                  "old": ["old", None, {"from": 3, "to": 6}]})

    def test_the_replaced_words_of_a_changed_line_keep_their_place(self) -> None:
        report = self.report("""
            const before = "Divide the excess by the whole risk.", now = "Divide the excess by its risk.";
            document.querySelector("#lines").append(...mergeLines(plainLines(before), plainLines(now)));
            const removed = document.querySelector("del"), range = document.createRange();
            range.selectNodeContents(removed);
            range.setStart(removed.lastChild.previousSibling, 0);
            report.words = range.toString();
            report.removed = removed.textContent;
            report.place = sourceRange(range, removed, {isAbsentIncluded: true});
            report.asPresent = sourceRange(range, document.querySelector("#lines"));""")
        self.assertEqual(report, {"removed": "the whole", "words": " whole", "place": {"from": 24, "to": 30}, "asPresent": None})


if __name__ == "__main__":
    unittest.main()
