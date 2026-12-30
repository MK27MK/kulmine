#!/usr/bin/env python3
"""The ids of the hooks' rules, against the rules files and the feedback of the hooks. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
import hook_rules  # noqa: E402

REGISTERED_SCRIPT = re.compile(r'run_hook\.py" "([^"]+)"')
# A script that sends work back prints one of these decisions of Claude Code.
SENDS_BACK = re.compile(r'"(?:deny|block)"')


def every_id() -> list[str]:
    return [rule["id"] for rules_file in hook_rules.rules_files() for rule in hook_rules.RULE.finditer(rules_file.read_text(encoding="utf-8"))]


def scripts() -> list[Path]:
    """Each Python file of the hooks, without the tests."""
    return [script for script in sorted(HOOKS.glob("*/*.py")) if not script.name.startswith("test_")]


def ids_cited_by_code() -> set[str]:
    return {rule_id for script in scripts() for rule_id in hook_rules.cited_ids(script)}


class RuleIds(unittest.TestCase):
    def test_each_id_closes_the_passage_of_its_rule_and_no_other(self) -> None:
        for rules_file in hook_rules.rules_files():
            with self.subTest(str(rules_file.relative_to(hook_rules.ROOT))):
                text = rules_file.read_text(encoding="utf-8")
                self.assertEqual(hook_rules.ID.findall(text), [rule["id"] for rule in hook_rules.RULE.finditer(text)],
                                 "write the id in backticks at the end of its paragraph, bullet or table row")
        self.assertEqual([rule_id for rule_id, n_of_rules in Counter(every_id()).items() if n_of_rules > 1], [])

    def test_code_cites_each_id_and_no_other(self) -> None:
        self.assertEqual(ids_cited_by_code(), set(every_id()))

    def test_every_hook_that_sends_work_back_names_the_broken_rule(self) -> None:
        hooks_json = (HOOKS / "hooks.json").read_text(encoding="utf-8")
        commands = [hook["command"] for entries in json.loads(hooks_json)["hooks"].values() for entry in entries for hook in entry["hooks"]]
        registered = {script[1] for command in commands if (script := REGISTERED_SCRIPT.search(command))}
        for script_name in registered:
            if SENDS_BACK.search((HOOKS / script_name).read_text(encoding="utf-8")):
                with self.subTest(script_name):
                    self.assertTrue(hook_rules.cited_ids(HOOKS / script_name), "give the broken rule an id and cite it")


class Sources(unittest.TestCase):
    def test_a_source_names_a_file_or_a_section_with_its_subsections(self) -> None:
        whole_file, section = map(hook_rules.ids_in, ("rules/git.md", "rules/git.md#Pushes"))
        self.assertLessEqual(set(section), set(whole_file))
        self.assertIn("PUSH001", section)
        self.assertNotIn("## Commits", hook_rules.source_text("rules/git.md#Pushes"))
        self.assertEqual(hook_rules.source_text("rules/git.md#No such section"), "")

    def test_the_text_of_a_rule_comes_without_its_id(self) -> None:
        self.assertEqual(hook_rules.text_of("PUSH001"), "Keep personal data out of a push to a public repository: a private email "
                         "address, a secret, a home folder path, a word of the user's list of private names.")
        self.assertEqual(hook_rules.text_of("PUSH999"), "")
        self.assertNotRegex(hook_rules.without_ids(hook_rules.source_text(hook_rules.REPLIES)), hook_rules.ID)

    def test_the_text_of_each_rule_reads_whole_outside_its_file(self) -> None:
        for rule_id in every_id():
            with self.subTest(rule_id):
                self.assertNotRegex(hook_rules.text_of(rule_id), r":$|\]\(", "keep the list of a rule in its sentence")

    def test_a_row_of_a_table_reads_as_its_cells_with_a_colon(self) -> None:
        row = hook_rules.RULE.search("| Code block | 12 lines `CHAT013` |")
        self.assertEqual(hook_rules.rule_text(row), "Code block: 12 lines")
        self.assertEqual(hook_rules.without_ids("| Code block | 12 lines `CHAT013` |"), "| Code block | 12 lines |")


if __name__ == "__main__":
    unittest.main()
