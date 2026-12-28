"""The one collection of the user's corrections: the entries of each place, and the steps that close them. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_copy  # noqa: E402
import corrections  # noqa: E402
import kb  # noqa: E402
import page_data  # noqa: E402
import session_comments  # noqa: E402
from kb_sides import AI, MINE  # noqa: E402
from test_ai_copy import run_git  # noqa: E402
from test_kb_sides import KELLY, SHARPE, VOLATILITY, TwoSides  # noqa: E402
from test_webapp import AppCase  # noqa: E402

GLOSSARY = """# Shop

## Language

**Order**:
A request for goods.
_Avoid_: Purchase

**Shelf**:
Where goods wait.
"""


class Collection(AppCase):
    def setUp(self) -> None:
        super().setUp()
        self.page = self.root / ".kulmine/pages/plan/checkout.html"
        (self.root / "GLOSSARY.md").write_text(GLOSSARY)
        (self.root / "RULES.md").write_text("# Rules\n\nShip on Fridays.\n")

    def run_command(self, *arguments: str, stdin: str = "") -> subprocess.CompletedProcess:
        environment = {**os.environ, "KULMINE_APP_HOME": str(page_data.HOME), "CLAUDE_CONFIG_DIR": str(self.root.parent / "claude"),
                       "KULMINE_CONFIG_HOME": str(kb.CONFIG.parent)}
        return subprocess.run([sys.executable, str(HERE / "corrections.py"), *arguments], cwd=self.root, env=environment,
                              input=stdin, capture_output=True, text=True)

    def listed(self, *flags: str) -> list[dict]:
        completed = self.run_command(*flags)
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))
        return [json.loads(line) for line in completed.stdout.splitlines()]

    def comment_everywhere(self) -> None:
        """One comment of the user on a page, on a section and on a term."""
        self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "comments", "operation": "add",
                                     "doc": {"quote": "fee", "section": "payment", "nth": 2, "text": "Which fee?",
                                             "at": "2026-12-20T10:00:00Z"}})
        self.post("/api/review/comment", {"path": "RULES.md", "key": "Rules", "text": "Never on Fridays."})
        self.post("/api/glossary/comment", {"term": "Order", "text": "Paid or not?"})

    def test_every_comment_waits_in_one_list_until_its_answer(self) -> None:
        self.comment_everywhere()
        on_page, on_section, on_term = self.listed("--waiting")
        self.assertEqual({part: on_page[part] for part in ("place", "section", "quote", "occurrence", "thread")},
                         {"place": str(self.page), "section": "payment", "quote": "fee", "occurrence": 3,
                          "thread": [{"role": "user", "text": "Which fee?", "at": "2026-12-20T10:00:00Z"}]})
        self.assertEqual((on_section["place"], on_section["section"]), (str(self.root / "RULES.md"), "Rules"))
        self.assertEqual((on_term["place"], on_term["section"]), (str(self.root / "GLOSSARY.md"), "Order"))
        self.assertEqual([correction["id"].partition(":")[0] for correction in (on_page, on_section, on_term)],
                         ["page", "context", "glossary"])
        for correction in (on_page, on_section, on_term):
            self.assertEqual(self.run_command("answer", correction["id"], "Fixed.").returncode, 0)
        self.assertEqual(self.listed("--waiting"), [])
        self.assertEqual([[turn["role"] for turn in correction["thread"]] for correction in self.listed("--all")],
                         [["user", "agent"]] * 3)

    def test_a_comment_stored_without_its_place_among_equal_quotes_stands_on_the_first(self) -> None:
        self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "comments", "operation": "add",
                                     "doc": {"quote": "fee", "text": "Which fee?", "at": "2026-12-01T10:00:00Z"}})
        self.assertEqual([comment["occurrence"] for comment in self.listed()], [1])

    def test_a_second_turn_of_the_user_reopens_the_thread(self) -> None:
        self.comment_everywhere()
        comment_id = self.listed("--waiting")[0]["id"]
        self.run_command("answer", comment_id, "The card's.")
        self.post("/api/page-data", {"page": "plan/checkout.html", "collection": "replies", "operation": "add",
                                     "doc": {"comment": comment_id.partition(":")[2], "role": "user", "text": "Say so.",
                                             "at": "9"}})
        reopened_thread = next(correction for correction in self.listed("--waiting") if correction["id"] == comment_id)["thread"]
        self.assertEqual([turn["text"] for turn in reopened_thread], ["Which fee?", "The card's.", "Say so."])

    def test_a_comment_on_another_project_shows_only_everywhere_and_takes_its_answer_from_here(self) -> None:
        other_page = self.root.parent / "blog/.kulmine/pages/post.html"
        other_page.parent.mkdir(parents=True)
        other_page.write_text("<title>Post</title>")
        page_data.write(other_page, "comments", "c1", "set", {"text": "Shorter.", "at": "2026-12-01"})
        self.assertEqual(self.listed(), [])
        self.assertEqual([correction["project"] for correction in self.listed("--everywhere")], [str(self.root.parent / "blog")])
        self.assertEqual(self.run_command("answer", "page:c1", "Cut by half.").returncode, 0)
        self.assertEqual(self.listed("--everywhere"), [])

    def test_the_comments_on_a_screen_of_the_app_belong_to_every_project(self) -> None:
        address = "@screen/architecture"
        self.post("/api/page-data", {"page": address, "collection": "comments", "operation": "add",
                                     "doc": {"quote": "Comments", "text": "Unclear", "at": "2026-12-20T10:00:00Z"}})
        # An update moves kulmine's files: the store recorded the screen where it was before.
        store_file = page_data.store_file(address)
        store_file.write_text(json.dumps({**json.loads(store_file.read_text()), "page": "/old/version/app/architecture.html"}))
        [on_screen] = self.listed("--waiting")
        self.assertEqual((on_screen["place"], on_screen["project"]), (str(HERE / "architecture.html"), ""))
        self.run_command("answer", on_screen["id"], "Reworded.")
        [reply] = json.loads(self.get(f"/api/page-data?page={address}")[1])["collections"]["replies"].values()
        self.assertEqual(reply["text"], "Reworded.")

    def test_a_comment_on_a_session_waits_for_its_answer_in_its_project_and_everywhere(self) -> None:
        comment_id = session_comments.add(self.root, "s1", "The tests pass.\n\nMerge it.", "Which tests?")
        session_comments.add(self.root.parent / "blog", "s2", "Done.", "Say what.")
        [on_session] = self.listed("--waiting")
        self.assertEqual({part: on_session[part] for part in ("id", "project", "place", "quote")},
                         {"id": f"session:{comment_id}", "project": str(self.root), "place": "session s1",
                          "quote": "The tests pass.\n\nMerge it."})
        self.assertEqual([turn["text"] for turn in on_session["thread"]], ["Which tests?"])
        self.assertEqual(self.listed(), [on_session])
        on_other_session = self.listed("--everywhere")[1]
        self.assertEqual(self.run_command("done", on_session["id"]).returncode, 1)
        for comment in (on_session, on_other_session):
            self.assertEqual(self.run_command("answer", comment["id"], "The cart's.").returncode, 0)
        self.assertEqual(self.listed("--everywhere"), [])
        self.assertEqual([[turn["role"] for turn in comment["thread"]] for comment in self.listed("--all")], [["user", "agent"]])
        self.assertEqual(self.run_command("answer", "session:gone", "x").returncode, 1)

    def term(self, name: str) -> dict:
        return next(term for term in json.loads(self.get("/api/glossary")[1])["terms"] if term["name"] == name)

    def save_term(self, old_name: str, **changes: str) -> str:
        term = self.term(old_name)
        fields = {part: term[part] for part in ("name", "aliases", "definition", "avoid")}
        return self.post("/api/glossary/save", {**fields, **changes, "old_name": old_name, "base": term["hash"]})[1]["correction"]

    def test_the_user_rewrites_a_term_and_the_undo_takes_the_correction_back(self) -> None:
        correction_id = self.save_term("Order", definition="A customer's request, paid or not.")
        self.assertEqual(self.save_term("Order", name="Sale"), correction_id)
        [rewritten] = self.listed()
        self.assertEqual((rewritten["id"], rewritten["section"]), (correction_id, "Sale"))
        self.assertEqual(rewritten["change"].splitlines()[1:], [
            "-**Order**:", "-A request for goods.", "+**Sale**:", "+A customer's request, paid or not.", " _Avoid_: Purchase"])
        self.assertEqual(self.save_term("Sale", name="Order", definition="A request for goods."), "")
        self.assertEqual(self.listed(), [])

    def test_a_term_deleted_and_put_back_is_no_correction_and_neither_is_a_new_one(self) -> None:
        shelf = self.term("Shelf")
        correction_id = self.post("/api/glossary/delete", {"name": "Shelf", "base": shelf["hash"]})[1]["correction"]
        self.assertEqual([correction["id"] for correction in self.listed()], [correction_id])
        self.post("/api/glossary/restore", {**shelf, "after": "Order"})
        self.assertEqual(self.post("/api/glossary/save", {"name": "Cart", "definition": "Goods picked.", "avoid": ""})[1]["correction"], "")
        self.assertEqual(self.listed(), [])

    def test_the_reason_goes_with_its_change_and_the_users_own_text_is_no_correction(self) -> None:
        correction_id = self.save_term("Order", definition="A request.")
        self.assertEqual(self.post("/api/corrections/explain", {"id": correction_id, "reason": " Too long. "})[0], 200)
        self.assertEqual(self.listed()[0]["reason"], "Too long.")
        self.assertEqual(self.save_term("Order", definition="A customer's request."), "")
        self.assertEqual(self.listed()[0]["change"].splitlines()[-2:], ["+A request.", " _Avoid_: Purchase"])
        self.assertEqual(self.post("/api/corrections/explain", {"id": "glossary:1", "reason": "x"})[0], 400)
        self.assertEqual(self.post("/api/corrections/explain", {"id": "nothing", "reason": "x"})[0], 400)

    def test_a_page_the_user_renamed_or_deleted_corrects_the_agent(self) -> None:
        renamed_id = self.post("/api/pages/rename", {"path": "plan/checkout.html", "title": "Checkout"})[1]["correction"]
        self.assertEqual(self.listed()[0]["change"].splitlines()[1:], ["-Ship the new checkout", "+Checkout"])
        self.post("/api/corrections/explain", {"id": renamed_id, "reason": "Too long."})
        deleted_id = self.post("/api/pages/delete", {"path": "plan/checkout.html"})[1]["correction"]
        self.assertEqual([(correction["id"], correction["change"].splitlines()[1:]) for correction in self.listed()],
                         [(renamed_id, ["-Ship the new checkout", "+Checkout"]), (deleted_id, ["-Checkout"])])
        self.post("/api/pages/restore", {"path": "plan/checkout.html"})
        self.assertEqual([correction["id"] for correction in self.listed()], [renamed_id])
        self.post("/api/pages/rename", {"path": "plan/checkout.html", "title": "Ship the new checkout"})
        self.assertEqual(self.listed(), [])

    def test_a_disabled_instruction_is_a_correction_while_it_stays_off(self) -> None:
        change_id = self.save_term("Order", definition="A request.")
        answer = self.post("/api/review/disable", {"path": "RULES.md", "text": "Ship on Fridays.",
                                                   "start": {"line": 3, "column": 0}, "end": {"line": 4, "column": 0}})[1]
        self.post("/api/corrections/explain", {"id": answer["correction"], "reason": "Nobody is there on Saturday."})
        rewritten, turned_off = self.listed()
        self.assertEqual((rewritten["id"], turned_off["id"]), (change_id, answer["correction"]))
        self.assertEqual((turned_off["place"], turned_off["change"].splitlines()[1:], turned_off["reason"]),
                         (str(self.root / "RULES.md"), ["-Ship on Fridays."], "Nobody is there on Saturday."))
        enabled = self.post("/api/review/enable", {"path": "RULES.md", "id": answer["done"]["id"]})[1]
        approved = self.post("/api/review/approve", {"path": "RULES.md", "key": "Rules", "text": enabled["sections"][0]["text"],
                                                     "approved": True})[1]
        # The screen asks a reason only when the response holds a correction.
        self.assertEqual((enabled.get("correction"), approved.get("correction")), (None, None))
        self.assertEqual([correction["id"] for correction in self.listed()], [change_id])

    def test_words_disabled_inside_a_line_show_the_whole_line(self) -> None:
        self.post("/api/review/disable", {"path": "RULES.md", "text": " on Fridays", "start": {"line": 3, "column": 4},
                                          "end": {"line": 3, "column": 15}})
        self.assertEqual(self.listed()[0]["change"].splitlines()[1:], ["-Ship on Fridays.", "+Ship."])

    def test_a_deleted_markdown_file_is_a_correction_until_it_comes_back(self) -> None:
        correction_id = self.post("/api/context/delete", {"path": "RULES.md"})[1]["correction"]
        self.post("/api/corrections/explain", {"id": correction_id, "reason": "The code says it."})
        [deleted] = self.listed()
        self.assertEqual((deleted["id"], deleted["place"], deleted["reason"]),
                         (correction_id, str(self.root / "RULES.md"), "The code says it."))
        self.assertEqual(deleted["change"].splitlines()[1:], ["-# Rules", "-", "-Ship on Fridays."])
        self.assertEqual(self.post("/api/context/restore", {"path": "RULES.md"})[1]["correction"], "")
        self.assertEqual(self.listed(), [])

    def test_a_long_change_is_cut_and_names_the_place_of_its_rest(self) -> None:
        (self.root / "RULES.md").write_text("Ship on Fridays.\n" * 1000)
        correction_id = self.post("/api/context/delete", {"path": "RULES.md"})[1]["correction"]
        [deleted] = self.listed()
        self.assertLess(len(deleted["change"]), 2 * corrections.MAX_CHANGE_CHARS)
        self.assertTrue(deleted["change"].endswith(f"(the rest: {correction_id} in {page_data.HOME / corrections.STORE})"))

    def test_one_answer_closes_a_thread_with_two_comments_on_a_passage(self) -> None:
        opener = {"path": "RULES.md", "key": "Rules", "quote": "Fridays", "nth": 0, "text": "Which ones?"}
        self.post("/api/review/comment", opener)
        self.post("/api/review/comment", {"answers": self.listed()[0]["id"].partition(":")[2], "text": "All of them?"})
        [on_passage] = self.listed("--waiting")
        self.assertEqual((on_passage["quote"], on_passage["occurrence"], [turn["text"] for turn in on_passage["thread"]]),
                         ("Fridays", 1, ["Which ones?", "All of them?"]))
        self.assertEqual(self.run_command("answer", on_passage["id"], "The first of the month.").returncode, 0)
        self.assertEqual(self.listed("--waiting"), [])
        [answered] = self.listed("--all")
        self.assertEqual([turn["role"] for turn in answered["thread"]], ["user", "user", "agent"])

    def test_what_was_listed_is_treated_and_the_comments_stay_open(self) -> None:
        self.comment_everywhere()
        change_id = self.save_term("Order", definition="A request.")
        listing = self.run_command().stdout
        self.assertEqual(len(listing.splitlines()), 4)
        closed = self.run_command("done", stdin=listing)
        self.assertEqual((closed.returncode, closed.stdout), (0, "1 marked as treated\n"))
        self.assertNotIn(change_id, [correction["id"] for correction in self.listed()])
        self.assertEqual(len(self.listed()), 3)
        self.assertIn(change_id, [correction["id"] for correction in self.listed("--all")])
        self.assertEqual(self.save_term("Order", definition="My own request."), "")

    def test_a_correction_is_refused_the_wrong_way_to_close_it(self) -> None:
        self.comment_everywhere()
        comment_id, change_id = self.listed("--waiting")[0]["id"], self.save_term("Order", definition="A request.")
        for arguments in (("done", comment_id), ("answer", change_id, "Done."), ("answer", "page:gone", "x"),
                          ("answer", comment_id, " "), ("done", "nothing")):
            refused = self.run_command(*arguments)
            self.assertEqual(refused.returncode, 1, arguments)
            self.assertTrue(refused.stderr.startswith("kulmine corrections: "), refused.stderr)

    def test_a_worktree_reads_the_changes_of_its_project(self) -> None:
        run_git(self.root, "add", "-A")
        run_git(self.root, "-c", "user.name=Ada", "-c", "user.email=ada@example.com", "commit", "-q", "-m", "Open the shop")
        worktree = self.root.parent / "shop-prices"
        run_git(self.root, "worktree", "add", "-q", str(worktree))
        change_id = self.save_term("Order", definition="A request.")
        self.assertEqual([correction["id"] for correction in self.listed("--root", str(worktree))], [change_id])


class KBEdits(TwoSides):
    """The user's edits in AI KB, on notes the agent rewrote."""

    def setUp(self) -> None:
        super().setUp()
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.",
                     "Return over volatility.\n\nIts inventor was born in 1934.\n\nCompare it on equal horizons.")

    def edit(self, path: str, old: str, new: str) -> dict:
        body = self.body(self.agent_kb, path)
        self.assertIn(old, body)
        return self.sides.edit(self.key(path, AI), AI, "body", body.replace(old, new), body)

    def kb_corrections(self) -> list[dict]:
        open_corrections = corrections.corrections(corrections.scope_of(self.root))
        return [correction for correction in open_corrections if correction["id"].startswith("kb:")]

    def test_a_deleted_line_is_a_correction_with_its_reason(self) -> None:
        correction_id = self.edit(SHARPE, "Its inventor was born in 1934.\n\n", "")["correction"]
        corrections.explain(correction_id, "Trivia")
        [deleted_line] = self.kb_corrections()
        self.assertEqual((deleted_line["id"], deleted_line["place"], deleted_line["reason"]),
                         (correction_id, str(self.agent_kb / SHARPE), "Trivia"))
        self.assertIn("\n-Its inventor was born in 1934.\n", deleted_line["change"])
        self.assertTrue(deleted_line["change"].startswith(f"{SHARPE}\n@@ "))
        self.assertNotIn("+", deleted_line["change"].partition("@@\n")[2])

    def test_the_keys_typed_one_after_the_other_are_one_correction(self) -> None:
        correction_ids = [self.edit(SHARPE, old, new)["correction"] for old, new in
                          (("1934", "19"), ("in 19", "in"), ("Its inventor was born in.\n\n", ""))]
        self.assertEqual(len(set(correction_ids)), 1)
        self.assertEqual([correction["id"] for correction in self.kb_corrections()], correction_ids[:1])

    def test_after_the_reason_the_next_edit_is_another_correction_and_one_undo_takes_back_all_the_typing(self) -> None:
        agent_text = self.body(self.agent_kb, SHARPE)
        correction_ids = []
        for old, new, reason in (("Its inventor was born in 1934.\n\n", "", "Trivia"), ("equal", "the same", "Plainer"),
                                 ("horizons", "periods", "")):
            correction_ids.append(self.edit(SHARPE, old, new)["correction"])
            corrections.explain(correction_ids[-1], reason)
        self.assertEqual(len(set(correction_ids)), 3)
        self.assertEqual({correction["id"] for correction in self.kb_corrections()}, set(correction_ids))
        self.sides.undo()
        self.assertEqual((self.kb_corrections(), self.body(self.agent_kb, SHARPE)), ([], agent_text))
        self.sides.redo()
        self.assertEqual(len(self.kb_corrections()), 1)
        self.assertIn("the same periods", self.body(self.agent_kb, SHARPE))

    def test_an_explained_edit_undone_in_the_text_is_no_correction(self) -> None:
        agent_text = self.body(self.agent_kb, SHARPE)
        inventor_paragraph = "Its inventor was born in 1934.\n\n"
        correction_id = self.edit(SHARPE, inventor_paragraph, "")["correction"]
        corrections.explain(correction_id, "Trivia")
        self.assertNotEqual(self.edit(SHARPE, "Compare", "Its inventor\n\nCompare")["correction"], "")
        self.assertEqual(self.edit(SHARPE, "Its inventor\n\n", inventor_paragraph)["correction"], "")
        self.assertEqual(self.kb_corrections(), [])
        next_id = self.edit(SHARPE, "equal", "the same")["correction"]
        self.assertEqual([correction["id"] for correction in self.kb_corrections()], [next_id])
        self.assertNotIn("reason", self.kb_corrections()[0])
        self.sides.undo()
        self.assertEqual((self.kb_corrections(), self.body(self.agent_kb, SHARPE)), ([], agent_text))

    def test_a_treated_edit_is_read_once(self) -> None:
        correction_id = self.edit(SHARPE, "in 1934", "long ago")["correction"]
        corrections.treat([correction_id])
        self.assertEqual(self.kb_corrections(), [])
        self.assertNotEqual(self.edit(SHARPE, "long ago", "in the thirties")["correction"], correction_id)
        self.assertEqual(len(self.kb_corrections()), 1)

    def test_an_edit_of_the_users_own_text_corrects_nothing(self) -> None:
        self.assertEqual(self.edit(VOLATILITY, "Spread", "The spread")["correction"], "")
        self.assertEqual(self.sides.edit(self.key(SHARPE), MINE, "body", "Mine.", "Return over volatility.")["correction"], "")
        self.assertEqual(self.kb_corrections(), [])

    def test_the_users_notes_brought_in_since_are_still_the_users(self) -> None:
        (self.kb / KELLY).write_text((self.kb / KELLY).read_text().replace("From the edge.", "From the edge alone."))
        ai_copy.open_copy(self.kb)
        self.assertEqual(self.edit(KELLY, "edge alone", "edge")["correction"], "")

    def test_a_note_the_user_moves_or_deletes_shows_without_the_links_that_followed(self) -> None:
        self.rewrite(self.agent_kb, VOLATILITY, "Spread of returns", "The agent's spread of returns")
        moved_id = self.sides.place(self.key(SHARPE, AI), AI, "Finance", "Sharpe")["correction"]
        [moved] = self.kb_corrections()
        self.assertEqual((moved["id"], moved["change"]), (moved_id, f"{SHARPE} → Finance/Sharpe.md"))
        self.sides.delete(self.key(VOLATILITY, AI), AI)
        deleted = self.kb_corrections()[-1]
        self.assertTrue(deleted["change"].startswith(VOLATILITY))
        self.assertIn("-The agent's spread of returns", deleted["change"])

    def test_a_private_folder_stays_out_of_the_collection(self) -> None:
        self.edit(SHARPE, "in 1934", "long ago")
        kb.save_excluded(self.kb, ["Finance/Quant"])
        self.assertEqual(self.kb_corrections(), [])

    def test_the_screen_receives_the_correction_of_an_edit(self) -> None:
        body = self.body(self.agent_kb, SHARPE)
        status, answer = self.post("/api/kb/change", {"operation": "edit", "key": self.key(SHARPE, AI), "side": AI, "part": "body",
                                                      "text": body.replace("1934", "1935"), "base": body})
        self.assertEqual((status, answer["correction"]), (200, self.kb_corrections()[0]["id"]))


if __name__ == "__main__":
    unittest.main()
