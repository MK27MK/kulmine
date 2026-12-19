#!/usr/bin/env python3
"""The guides and languages the `inject_*` hooks put in the context. Run with
`python3 -I -m unittest discover -s hooks/guides`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inject_guides  # noqa: E402
import inject_languages  # noqa: E402


def run_hook(script: str, event: str, cwd: Path = HERE) -> str:
    env = {name: setting for name, setting in os.environ.items() if name not in {"KULMINE_STYLE", "CLAUDE_CODE_REMOTE"}}
    return subprocess.run([sys.executable, "-I", str(HERE / script)], input=json.dumps(
        {"hook_event_name": event, "cwd": str(cwd)}), env=env, capture_output=True, text=True, check=True).stdout


def context(script: str, event: str) -> str:
    hook_output = run_hook(script, event)
    return json.loads(hook_output)["hookSpecificOutput"]["additionalContext"] if hook_output else ""


class LanguagesTest(unittest.TestCase):
    def test_defaults_without_config(self):
        with tempfile.TemporaryDirectory() as folder:
            languages = inject_languages.languages(Path(folder))
            self.assertIn("chat and pages in the language of the user's last message", languages)
            self.assertIn("issue tracker (titles, descriptions, comments) in `en`", languages)
            self.assertIn("in `en`.", languages)
            self.assertIn("The chat keeps its language even right after you read", languages)

    def test_config_found_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".kulmine").mkdir()
            (Path(folder) / ".kulmine/config.json").write_text(
                '{"language": {"tracker": "it", "work": "de", "chat": "fr"}}')
            (Path(folder) / "src").mkdir()
            languages = inject_languages.languages(Path(folder) / "src")
            self.assertIn("pages in `fr`", languages)
            self.assertIn("comments) in `it`", languages)
            self.assertIn("PRs) in `de`", languages)

    def test_broken_config_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".kulmine").mkdir()
            (Path(folder) / ".kulmine/config.json").write_text("{")
            self.assertIn("in `en`", inject_languages.languages(Path(folder)))

    def test_languages_reach_every_prompt_and_subagent_only(self):
        self.assertIn("Languages:", context("inject_languages.py", "UserPromptSubmit"))
        self.assertIn("Languages:", context("inject_languages.py", "SubagentStart"))
        self.assertEqual(run_hook("inject_languages.py", "SessionStart"), "")


class GuidesTest(unittest.TestCase):
    def test_the_main_session_also_carries_the_chat_rules_and_a_subagent_only_the_guides(self):
        chat_rules = inject_guides.CHAT.read_text(encoding="utf-8").strip()
        writing_rules = inject_guides.JUDGED[1].read_text(encoding="utf-8").strip()
        session_guides = context("inject_guides.py", "SessionStart")
        self.assertIn(chat_rules, session_guides)
        self.assertNotIn(writing_rules, session_guides)
        subagent_guides = context("inject_guides.py", "SubagentStart")
        self.assertEqual(subagent_guides, inject_guides.rules())
        self.assertNotIn(chat_rules, subagent_guides)
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit"), "")

    def test_cloud_sessions_also_carry_the_judged_rules(self):
        cloud_guides = inject_guides.rules(is_cloud=True)
        for rule in inject_guides.JUDGED:
            self.assertIn(rule.read_text(encoding="utf-8").strip(), cloud_guides)

    def test_judged_rules_are_the_ones_the_judges_read(self):
        sys.path.insert(0, str(inject_guides.ROOT / "hooks" / "judge"))
        import judges
        sources = {source.partition("#")[0] for judge in [judges.STOP_JUDGE, judges.EDIT_JUDGE, judges.PUBLISH_JUDGE]
                   for source in judge["sources"]}
        self.assertEqual({str(rule.relative_to(inject_guides.ROOT)) for rule in inject_guides.JUDGED}, sources)


if __name__ == "__main__":
    unittest.main()
