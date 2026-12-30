import tempfile
import unittest
from pathlib import Path

import build


class BuildTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name)
        self.n_of_weeks = build.build(self.site)

    def test_writes_a_page_for_each_week(self):
        self.assertEqual(len(list((self.site / "weeks").glob("*.html"))), self.n_of_weeks)

    def test_home_is_the_last_week(self):
        self.assertIn("<h1>Greenhouse, week 2026-50</h1>", (self.site / "index.html").read_text(encoding="utf-8"))

    def test_style_has_the_theme(self):
        self.assertIn("--background: #fafaf9;", (self.site / "style.css").read_text(encoding="utf-8"))

    def test_anchor(self):
        self.assertEqual(build.anchor_of("Winter lettuce"), "winter-lettuce")


if __name__ == "__main__":
    unittest.main()
