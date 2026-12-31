"""The Search tab of the Context and Architecture screens: the passages it finds in the files under review. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import sys
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_webapp  # noqa: E402


class ReviewTextSearch(test_webapp.AppCase):
    def setUp(self) -> None:
        super().setUp()
        (self.root / "docs").mkdir()
        (self.root / "docs" / "till.md").write_text("Count the coins.\n\n# Till\n\nOpen it at nine.\n\n## Closing\n\nCount the till, then the coins.\n")
        (self.root / "GLOSSARY.md").write_text("## Language\n\n**Till**:\nThe drawer with the coins.\n")
        (self.root / "AGENTS.md").write_text("# Agents\n\nName the till by its number.\n")

    def found(self, query: str, side: str = "context") -> dict:
        status, answer = self.get(f"/api/review/search-text?side={side}&q={urllib.parse.quote(query)}")
        self.assertEqual(status, 200)
        return json.loads(answer)

    def parts(self, query: str, side: str = "context") -> dict[str, list[str]]:
        return {file["path"]: [passage["part"] for passage in file["passages"]] for file in self.found(query, side)["files"]}

    def test_each_side_finds_its_own_files(self) -> None:
        self.assertEqual(self.parts("till", "harness"), {"AGENTS.md": ["Agents"]})
        self.assertEqual(set(self.parts("till")), {"GLOSSARY.md", "docs/till.md"})

    def test_a_passage_names_its_section_or_its_term(self) -> None:
        self.assertEqual(self.parts("coins"), {"GLOSSARY.md": ["Till"], "docs/till.md": ["(top of the file)", "Till › Closing"]})

    def test_a_heading_is_part_of_the_text(self) -> None:
        self.assertEqual(self.parts("closing"), {"docs/till.md": ["Till › Closing"]})

    def test_a_passage_holds_the_words_around_the_match(self) -> None:
        found = self.found('"then the coins"')
        self.assertEqual(found["n_of_matches"], 1)
        self.assertEqual(found["files"][0]["passages"][0]["pieces"], ["Count the till, ", "then the coins", "."])

    def test_no_words_find_nothing(self) -> None:
        self.assertEqual(self.found(" "), {"files": [], "n_of_matches": 0, "is_cut": False})


if __name__ == "__main__":
    unittest.main()
