#!/usr/bin/env python3
"""The model judges: their rules, their prompts, and that none is a prompt hook. Run with
`python3 -I -m unittest discover -s hooks/judge`."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judges  # noqa: E402
from hook_rules import ids_in  # noqa: E402


class Judges(unittest.TestCase):
    def test_judges_read_only_the_hooks_rules(self) -> None:
        sources = {source.partition("#")[0] for judge in judges.JUDGES for source in judge["sources"]}
        self.assertEqual(sources, {"hooks/chat/rules.md", "hooks/instructions/rules.md", "hooks/kb/rules.md",
                                   "hooks/writing/rules.md"})

    def test_the_stop_judges_rewrites_keep_within_the_code_limits(self) -> None:
        prompt = judges.judge_prompt(judges.STOP_JUDGE)
        for limit in (judges.MAX_REPORT_CHARS, judges.MAX_PAGE_CHARS, judges.MAX_ANSWER_CHARS):
            self.assertIn(f"at most {limit}", prompt)

    def test_no_hook_is_a_prompt_hook(self) -> None:
        manifest = json.loads((judges.ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        hook_types = {hook["type"] for entries in manifest["hooks"].values() for entry in entries
                      for hook in entry["hooks"]}
        self.assertNotIn("prompt", hook_types)

    def test_every_named_section_has_rules(self) -> None:
        for source in {source for judge in judges.JUDGES for source in judge["sources"] if "#" in source}:
            self.assertIn("\n- ", judges.source_text(source), source)
        self.assertNotIn("# Coding", judges.source_text(judges.WRITING))
        self.assertIn("At the top", judges.source_text(judges.PAGE))

    def test_the_text_judges_ask_for_quotes(self) -> None:
        for judge in (judges.EDIT_JUDGE, judges.SKILL_NOTE_JUDGE, judges.PUBLISH_JUDGE):
            self.assertIn("`quote`", judges.judge_prompt(judge))

    def test_the_text_judges_let_a_known_id_pass_without_a_definition(self) -> None:
        for judge in (judges.EDIT_JUDGE, judges.HARNESS_EDIT_JUDGE, judges.PUBLISH_JUDGE):
            with self.subTest(judge["surface"]):
                self.assertIn(judges.KNOWN_IDS_PASS, judges.judge_prompt(judge))

    def test_a_judge_reads_the_ids_of_its_rules_and_the_ones_to_leave_out(self) -> None:
        for judge in judges.JUDGES:
            prompt = judges.judge_prompt(judge)
            with self.subTest(judge["surface"]):
                self.assertTrue(all(f"- `{rule_id}` " in prompt for source in judge["sources"] for rule_id in ids_in(source)))
                self.assertLessEqual(set(judge["left_out"]), {rule_id for source in judge["sources"] for rule_id in ids_in(source)})
                self.assertEqual("leave them out: " in prompt, bool(judge["left_out"]))


if __name__ == "__main__":
    unittest.main()
