#!/usr/bin/env python3
"""The ids of the hooks' rules, against the rules files, the feedback of the hooks and the prompts of the judges. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path[:0] = [str(HOOKS), *(str(HOOKS / folder) for folder in ("chat", "judge", "kb", "stop"))]
import agent_notes  # noqa: E402
import check_final_message  # noqa: E402
import end_turn  # noqa: E402
import hook_rules  # noqa: E402
import judges  # noqa: E402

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

    def test_code_cites_only_ids_of_rules(self) -> None:
        self.assertEqual(ids_cited_by_code() - set(every_id()), set())

    def test_every_hook_that_sends_work_back_names_the_broken_rule(self) -> None:
        hooks_json = (HOOKS / "hooks.json").read_text(encoding="utf-8")
        commands = [hook["command"] for entries in json.loads(hooks_json)["hooks"].values() for entry in entries for hook in entry["hooks"]]
        registered = {script[1] for command in commands if (script := REGISTERED_SCRIPT.search(command))} | set(end_turn.CHECK_SCRIPTS)
        judge_hooks = {judge["hook"].partition("/")[2] for judge in judges.JUDGES}
        self.assertLessEqual(judge_hooks, registered)
        for script_name in registered - judge_hooks:
            if SENDS_BACK.search((HOOKS / script_name).read_text(encoding="utf-8")):
                with self.subTest(script_name):
                    self.assertTrue(hook_rules.cited_ids(HOOKS / script_name), "give the broken rule an id and cite it")

    def test_code_checks_the_rules_a_judge_leaves_out(self) -> None:
        for judge in judges.JUDGES:
            with self.subTest(judge["surface"]):
                self.assertLessEqual(set(judge["left_out"]), ids_cited_by_code())

    def test_the_limits_in_the_rules_are_those_of_the_code(self) -> None:
        for rule_id, limits in {
                "CHAT008": [check_final_message.MAX_PAGE_CHARS], "CHAT010": [check_final_message.MAX_REPORT_CHARS],
                "CHAT012": [check_final_message.MAX_ANSWER_CHARS], "CHAT013": [check_final_message.MAX_CODE_LINES],
                "KB003": [agent_notes.MAX_DESCRIPTION_WORDS], "KB010": [agent_notes.MAX_KB_SKILL_WORDS],
                "KB017": [agent_notes.MAX_PHASE_WORDS, agent_notes.MAX_WORDS_OUTSIDE_PHASES],
                "KB018": [agent_notes.MAX_USE_WORDS]}.items():
            with self.subTest(rule_id):
                self.assertEqual([int(number.replace(",", "")) for number in re.findall(r"\b\d[\d,]*", hook_rules.text_of(rule_id))], limits)


class Sources(unittest.TestCase):
    def test_a_source_names_a_file_or_a_section_with_its_subsections(self) -> None:
        whole_file, section = map(hook_rules.ids_in, ("rules/writing.md", "rules/writing.md#Sentences"))
        self.assertLess(set(section), set(whole_file))
        self.assertIn("TEXT014", section)
        self.assertNotIn("TEXT001", section)
        self.assertEqual(hook_rules.source_text("rules/writing.md#No such section"), "")

    def test_the_text_of_a_rule_comes_without_its_id(self) -> None:
        self.assertEqual(hook_rules.text_of("TEXT014"), "Don't use em dashes.")
        self.assertEqual(hook_rules.text_of("TEXT999"), "")
        self.assertNotRegex(hook_rules.without_ids(hook_rules.source_text(hook_rules.REPLIES)), hook_rules.ID)

    def test_the_text_of_each_rule_reads_whole_outside_its_file(self) -> None:
        for rule_id in every_id():
            with self.subTest(rule_id):
                self.assertNotRegex(hook_rules.text_of(rule_id), r":$|\]\(", "keep the list of a rule in its sentence")

    def test_a_row_of_a_table_is_a_rule_and_keeps_its_bars_without_the_id(self) -> None:
        self.assertEqual(hook_rules.text_of("CHAT013"), "Code block: 12 lines")
        self.assertIn("\n| Code block | 12 lines |", hook_rules.without_ids(hook_rules.source_text(hook_rules.REPLIES)))


if __name__ == "__main__":
    unittest.main()
