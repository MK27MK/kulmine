#!/usr/bin/env python3
"""The languages and rules `kulmine.py` puts in the context. Run with `python3 -I -m unittest discover -s hooks/kulmine`."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kulmine  # noqa: E402


class LanguagesTest(unittest.TestCase):
    def test_defaults_without_config(self):
        with tempfile.TemporaryDirectory() as d:
            text = kulmine.languages(Path(d))
            self.assertIn("chat, pages and Artifacts in the language of the user's last message", text)
            self.assertIn("issue tracker (titles, descriptions, comments) in `en`", text)
            self.assertIn("in `en`.", text)
            self.assertIn("The chat keeps its language even right after you read", text)

    def test_config_found_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"language": {"tracker": "it", "work": "de", "chat": "fr"}}')
            (Path(d) / "src").mkdir()
            text = kulmine.languages(Path(d) / "src")
            self.assertIn("Artifacts in `fr`", text)
            self.assertIn("comments) in `it`", text)
            self.assertIn("PRs) in `de`", text)

    def test_broken_config_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text("{")
            self.assertIn("in `en`", kulmine.languages(Path(d)))


class RulesTest(unittest.TestCase):
    def test_session_start_carries_every_rule_file(self):
        text = kulmine.context("SessionStart", "", Path("."))
        for rule in kulmine.RULES.glob("*.md"):
            self.assertIn(rule.read_text(encoding="utf-8").strip(), text)

    def test_subagent_start_carries_style_and_rules(self):
        text = kulmine.context("SubagentStart", "style body", Path("."))
        self.assertTrue(text.startswith("style body"))
        self.assertIn(kulmine.rules(), text)

    def test_user_prompt_submit_leaves_the_rules_out(self):
        self.assertNotIn(kulmine.rules(), kulmine.context("UserPromptSubmit", "# kulmine\n\nCore.", Path(".")))


if __name__ == "__main__":
    unittest.main()
