"""The Search tab of the knowledge base (KB) screen: the passages it finds in the text of the notes. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import sys
import unicodedata
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kb  # noqa: E402
import kb_api  # noqa: E402
import kb_text_search  # noqa: E402
from kb_compare import AI, MINE  # noqa: E402
from test_kb_sides import KELLY, SHARPE, VOLATILITY, TwoSides  # noqa: E402


class TextSearch(TwoSides):
    def notes(self, query: str) -> dict[str, dict]:
        return {note["path"]: note for note in self.sides.search_text(query)["notes"]}

    def write(self, folder: Path, path: str, text: str) -> None:
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)

    def test_each_passage_has_its_place_in_the_note(self) -> None:
        [passage] = self.notes("odds")[KELLY]["passages"]
        self.assertEqual(passage, {"part": "body", "line": 3, "column": 8, "length": 4,
                                   "pieces": ["And the ", "odds", ", see [[Volatility]]."]})
        [passage] = self.notes("bet")[KELLY]["passages"]
        self.assertEqual((passage["part"], passage["pieces"]), ("summary", ["", "Bet", " sizing."]))

    def test_every_word_is_in_the_note_and_quotes_hold_a_phrase(self) -> None:
        self.assertEqual(list(self.notes("odds edge")), [KELLY])
        self.assertEqual(self.notes("odds returns"), {})
        self.assertEqual(list(self.notes('"the odds"')), [KELLY])
        self.assertEqual(self.notes('"odds the"'), {})
        self.assertEqual(self.sides.search_text(' " ')["notes"], [])

    def test_a_word_may_be_in_the_name_alone_when_another_is_in_the_text(self) -> None:
        self.assertEqual(list(self.notes("kelly odds")), [KELLY])
        self.assertEqual(self.notes("kelly"), {})

    def test_case_and_the_encoding_of_accents_make_no_difference(self) -> None:
        self.write(self.kb, "Città.md", unicodedata.normalize("NFD", "La città è bella."))
        self.assertEqual(self.notes("CITTÀ")["Città.md"]["n_of_matches"], 1)

    def test_the_column_counts_characters_as_the_browser_does(self) -> None:
        self.write(self.kb, "Rocket.md", "🚀 launch 🚀")
        [passage] = self.notes("launch")["Rocket.md"]["passages"]
        self.assertEqual((passage["column"], passage["length"]), (3, 6))

    def test_a_long_paragraph_gives_a_passage_for_each_distant_match(self) -> None:
        self.write(self.kb, "Long.md", f"needle and needle {'word ' * 100}needle {'word ' * 100}")
        note = self.notes("needle")["Long.md"]
        self.assertEqual((note["n_of_matches"], len(note["passages"])), (3, 2))
        self.assertEqual(note["passages"][1]["pieces"][1], "needle")
        self.assertTrue(note["passages"][1]["pieces"][0].startswith("…word"))
        self.assertTrue(note["passages"][1]["pieces"][-1].endswith("word…"))

    def test_ai_kb_adds_the_notes_my_kb_lacks(self) -> None:
        self.write(self.agent_kb, "lessons/Leverage.md", "Size before you lever the odds.")
        self.rewrite(self.agent_kb, SHARPE, "Return over volatility.", "Return over the odds.")
        self.assertEqual({path: note["side"] for path, note in self.notes("odds").items()}, {KELLY: MINE, "lessons/Leverage.md": AI})

    def test_a_private_note_stays_out(self) -> None:
        self.write(self.kb, "Health/Checkup.md", "Blood pressure readings.")
        kb.save_excluded(self.kb, ["Health"])
        self.assertEqual(self.notes("pressure"), {})

    def test_the_words_of_a_page_leave_out_its_code(self) -> None:
        self.write(self.kb, "Report.html", "<!doctype html><title>Report</title><script>const hidden = 1</script><p>Drawdown of the year</p>")
        self.assertEqual(self.notes("drawdown")["Report.html"]["passages"][0]["part"], "page")
        self.assertEqual(self.notes("hidden"), {})

    def test_too_many_passages_are_cut_and_still_counted(self) -> None:
        self.write(self.kb, "Many.md", "needle\n" * 5)
        with mock.patch.object(kb_text_search, "MAX_PASSAGES", 3):
            found = self.sides.search_text("needle")
        self.assertEqual((len(found["notes"][0]["passages"]), found["n_of_matches"], found["is_cut"]), (3, 5, True))

    def test_the_route_answers_with_the_passages(self) -> None:
        kb_api._sides_by_kb.clear()
        found = json.loads(self.get(f"/api/kb/search-text?q={urllib.parse.quote('risk in')}")[1])
        self.assertEqual([note["path"] for note in found["notes"]], [VOLATILITY])


if __name__ == "__main__":
    unittest.main()
