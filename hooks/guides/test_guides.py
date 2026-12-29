#!/usr/bin/env python3
"""The guides and languages the `inject_*` hooks put in the context. Run with
`python3 -I -m unittest discover -s hooks/guides`."""

from __future__ import annotations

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
import hook_rules  # noqa: E402
from settings import choose  # noqa: E402

# The rules the model checks hold, which a cloud session reads up front.
JUDGED = (inject_guides.REPLIES, inject_guides.WRITING, inject_guides.NAMING)
LONG_TERM, MVP = (inject_guides.text(f"{inject_guides.SOLUTIONS}#{heading}") for heading in (inject_guides.LONG_TERM, inject_guides.MVP))
HOOKS_BY_EVENT = json.loads((inject_guides.ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
# Claude Code keeps a longer text of a hook in a file and shows the agent only its first 2,000 characters
# (https://code.claude.com/docs/en/hooks.md#json-output).
TEXT_LIMIT_CHARACTERS = 10_000


def run_hook(script: str, event: str, cwd: Path, *arguments: str, data_folder: Path | None = None) -> str:
    env = {name: setting for name, setting in os.environ.items() if name not in {"KULMINE_STYLE", "CLAUDE_CODE_REMOTE"}}
    env.update(CLAUDE_PLUGIN_DATA=str(data_folder or cwd / "plugin-data"), KULMINE_CONFIG_HOME=str(cwd))
    return subprocess.run([sys.executable, "-I", str(HERE / script), *arguments], input=json.dumps(
        {"hook_event_name": event, "cwd": str(cwd), "session_id": "s1"}), env=env, capture_output=True, text=True,
        check=True).stdout


def context(script: str, event: str, cwd: Path, *arguments: str) -> str:
    hook_output = run_hook(script, event, cwd, *arguments)
    return json.loads(hook_output)["hookSpecificOutput"]["additionalContext"] if hook_output else ""


class Project(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()


class LanguagesTest(Project):
    def write_config(self, text: str) -> None:
        (self.root / ".kulmine").mkdir()
        (self.root / ".kulmine/config.json").write_text(text)

    def test_defaults_without_config(self) -> None:
        languages = inject_languages.languages(self.root)
        self.assertIn("chat and pages in the language of the user's last message", languages)
        self.assertIn("issue tracker (titles, descriptions, comments) in `en`", languages)
        self.assertIn("in `en`.", languages)
        self.assertIn("The chat keeps its language even right after you read", languages)

    def test_config_found_from_a_subfolder(self) -> None:
        self.write_config('{"language": {"tracker": "it", "work": "de", "chat": "fr"}}')
        (self.root / "src").mkdir()
        languages = inject_languages.languages(self.root / "src")
        self.assertIn("pages in `fr`", languages)
        self.assertIn("comments) in `it`", languages)
        self.assertIn("PRs) in `de`", languages)

    def test_broken_config_falls_back_to_defaults(self) -> None:
        self.write_config("{")
        self.assertIn("in `en`", inject_languages.languages(self.root))

    def test_languages_reach_every_prompt_and_subagent_only(self) -> None:
        self.assertIn("Languages:", context("inject_languages.py", "UserPromptSubmit", self.root))
        self.assertIn("Languages:", context("inject_languages.py", "SubagentStart", self.root))
        self.assertEqual(run_hook("inject_languages.py", "SessionStart", self.root), "")


class GuidesTest(Project):
    def test_the_rules_on_commits_reach_the_main_session_of_a_repository(self) -> None:
        commit_rules = inject_guides.text(inject_guides.COMMITS)
        self.assertNotIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))
        (self.root / ".git").mkdir()
        self.assertIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))
        self.assertNotIn(commit_rules, context("inject_guides.py", "SubagentStart", self.root))
        choose(self.root, "commits", "off")
        self.assertNotIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))

    def test_turning_commits_off_or_on_reaches_an_open_session_once(self) -> None:
        (self.root / ".git").mkdir()
        context("inject_guides.py", "SessionStart", self.root)
        for option, words in (("off", "commit only when the user asks"), ("on", inject_guides.text(inject_guides.COMMITS))):
            choose(self.root, "commits", option)
            self.assertIn(words, context("inject_guides.py", "UserPromptSubmit", self.root))
            self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")
        choose(self.root, "commits", "off")
        (self.root / ".git").rmdir()
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")

    def test_a_session_whose_choice_cannot_be_remembered_hears_no_switch(self) -> None:
        (self.root / ".git").mkdir()
        blocked = self.root / "blocked"
        blocked.write_text("a file where the plugin's data folder should be")
        choose(self.root, "commits", "off")
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root, data_folder=blocked), "")

    def test_judged_rules_are_the_ones_the_judges_read(self) -> None:
        sys.path.insert(0, str(inject_guides.ROOT / "hooks" / "judge"))
        import judges
        sources = {source for judge in [judges.STOP_JUDGE, judges.EDIT_JUDGE, judges.PUBLISH_JUDGE] for source in judge["sources"]}
        # Every agent reads the guide on judgment, and the skill on pages brings its own rule.
        self.assertEqual(set(JUDGED), sources - {judges.DISAGREEMENT, judges.PAGE})

    def test_an_agent_reads_the_rules_without_their_ids(self) -> None:
        for source in (*JUDGED, inject_guides.COMMITS):
            with self.subTest(source):
                self.assertTrue(hook_rules.ids_in(source))
                self.assertEqual(hook_rules.ID.findall(inject_guides.text(source)), [])
                self.assertEqual(inject_guides.text(source).count("\n"), hook_rules.source_text(source).count("\n"))

    def test_a_project_that_turned_the_notes_off_gets_no_guide_on_the_kb(self) -> None:
        kb_guide = inject_guides.text(inject_guides.KB)
        self.assertIn(kb_guide, inject_guides.rules(self.root))
        choose(self.root, "kb_notes", "off")
        self.assertNotIn(kb_guide, context("inject_guides.py", "SessionStart", self.root))
        choose(self.root, "kb_notes", "on")
        self.assertIn(kb_guide, context("inject_guides.py", "UserPromptSubmit", self.root))
        choose(self.root, "kb_notes", "off")
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")


class ManualStepsTest(Project):
    def headings(self, guide: str) -> list[str]:
        return [line for line in guide.splitlines() if line.startswith("#")]

    def test_the_main_session_gets_the_section_of_the_projects_choice(self) -> None:
        for option, sections in ((None, ["## Adaptive", "## Merges you make"]), ("never", ["## Never", "## Merges you make"]),
                                 ("always", ["## Always"])):
            with self.subTest(option):
                if option:
                    choose(self.root, "manual_steps", option)
                self.assertEqual(self.headings(context("inject_guides.py", "SessionStart", self.root, "steps")),
                                 ["# Manual steps", *sections])

    def test_the_other_guides_leave_them_out(self) -> None:
        for event in ("SessionStart", "SubagentStart"):
            self.assertNotIn("# Manual steps", context("inject_guides.py", event, self.root))

    def test_another_choice_reaches_an_open_session_once(self) -> None:
        context("inject_guides.py", "SessionStart", self.root)
        for option, section in (("always", "## Always"), ("adaptive", "## Adaptive")):
            choose(self.root, "manual_steps", option)
            guide = context("inject_guides.py", "UserPromptSubmit", self.root)
            self.assertIn("replace the earlier ones", guide)
            self.assertIn(section, self.headings(guide))
            self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")


class StartTextsTest(Project):
    """The texts all the hooks of an event add for the agent, with every part on and each text at its longest."""

    def setUp(self) -> None:
        super().setUp()
        self.shop, notes = self.root / "shop", self.root / "notes"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.shop)], check=True)
        (self.shop / ".kulmine").mkdir()
        (self.shop / ".kulmine/config.json").write_text(json.dumps(
            {"tracker": {"kind": "linear", "team": "SHOP"}, "settings": {"solutions": "mvp"}}))
        notes.mkdir()
        (self.root / "config.json").write_text(json.dumps({"kb": str(notes)}))
        (self.root / "transcript.jsonl").write_text(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {
            "role": "user", "content": "Add a coupon field to the checkout. " * 1000}}))

    def hook_texts(self, event: str, is_cloud: bool = False) -> list[str]:
        env = {name: setting for name, setting in os.environ.items() if not name.startswith(("KULMINE_", "CLAUDE"))}
        env.update(CLAUDE_PLUGIN_ROOT=str(inject_guides.ROOT), CLAUDE_PLUGIN_DATA=str(self.root / "data"),
                   HOME=str(self.root), KULMINE_CONFIG_HOME=str(self.root), CLAUDE_CODE_REMOTE=str(is_cloud).lower(),
                   CLAUDE_ENV_FILE=str(self.root / "session-env"))
        payload = json.dumps({"hook_event_name": event, "cwd": str(self.shop), "session_id": "s1", "agent_id": "a1",
                              "agent_type": "kulmine:verifier", "transcript_path": str(self.root / "transcript.jsonl")})
        texts = []
        for command in (hook["command"] for entry in HOOKS_BY_EVENT[event] for hook in entry["hooks"]):
            printed_json = subprocess.run(command, shell=True, input=payload, env=env, cwd=self.shop, capture_output=True,
                                          text=True, check=True).stdout
            hook_output = json.loads(printed_json or "{}")
            texts += [hook_output.get("systemMessage", ""),
                      hook_output.get("hookSpecificOutput", {}).get("additionalContext", "")]
        return texts

    def test_each_agent_gets_its_rules_whole(self) -> None:
        guides = [inject_guides.JUDGMENT, inject_guides.KB, inject_guides.READER, *(f"{inject_guides.SOLUTIONS}#{heading}" for heading in (
            "Request", "Faults", "Design", inject_guides.MVP))]
        commits, replies = inject_guides.COMMITS, inject_guides.REPLIES
        for event, is_cloud, rule_files in (("SessionStart", False, [*guides, commits, replies]),
                                            ("SessionStart", True, [*guides, commits, *JUDGED]),
                                            ("SubagentStart", False, guides),
                                            ("SubagentStart", True, [*guides, *JUDGED])):
            with self.subTest(event=event, is_cloud=is_cloud):
                texts = self.hook_texts(event, is_cloud)
                arrived_files = {rule_file for rule_file in (*guides, commits, *JUDGED)
                                 if any(inject_guides.text(rule_file) in text for text in texts)}
                self.assertEqual(arrived_files, set(rule_files))
                self.assertEqual(inject_guides.steps_rules("adaptive") in texts, event == "SessionStart")
                for words in ["Linear is not connected"] + (
                        ["the user's latest requests"] if event == "SubagentStart" else []):
                    self.assertTrue(any(words in text for text in texts), words)
                self.assertLessEqual(max(map(len, texts)), TEXT_LIMIT_CHARACTERS)

    def test_a_long_product_file_leaves_the_other_rules_whole(self) -> None:
        (self.shop / "PRODUCT.md").write_text("# Product\n\n## Scale\n\n" + "Build for one shop, with room for ten.\n" * 500)
        for event in ("SessionStart", "SubagentStart"):
            texts = self.hook_texts(event)
            self.assertTrue(any("(the rest is in `PRODUCT.md`)" in text for text in texts))
            self.assertLessEqual(max(map(len, texts)), TEXT_LIMIT_CHARACTERS)

    def test_the_shell_of_a_cloud_session_finds_the_command_the_guides_name(self) -> None:
        self.hook_texts("SessionStart")
        self.assertFalse((self.root / "session-env").exists())
        for option in ("on", "off"):
            with self.subTest(kb_notes=option):
                (self.root / "session-env").unlink(missing_ok=True)
                choose(self.shop, "kb_notes", option)
                self.hook_texts("SessionStart", is_cloud=True)
                shell = subprocess.run(["sh", "-c", '. "$0"; command -v kulmine', str(self.root / "session-env")],
                                       env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
                self.assertEqual(shell.stdout.strip(), str(inject_guides.ROOT / "bin" / "kulmine"))


class SolutionsTest(Project):
    def choose_mvp(self) -> None:
        (self.root / ".kulmine").mkdir()
        (self.root / ".kulmine/config.json").write_text(json.dumps({"settings": {"solutions": "mvp"}}))

    def test_a_project_without_words_of_its_own_gets_long_term_solutions(self) -> None:
        self.assertIn(LONG_TERM, inject_guides.rules(self.root))
        (self.root / "PRODUCT.md").write_text("# Product\n\n## Vision\n\nScale is for later.\n")
        self.assertIn(LONG_TERM, inject_guides.rules(self.root))

    def test_the_scale_section_of_the_product_file_replaces_the_choice_for_every_agent(self) -> None:
        self.choose_mvp()
        scale = "## Scale\n\nBuild for one shop.\n\n### Later\n\nLeave room for ten."
        (self.root / "PRODUCT.md").write_text(f"# Product\n\nA shop.\n\n{scale}\n\n## Notes\n\nNone.\n")
        (self.root / ".git").mkdir()
        (self.root / "src").mkdir()
        for folder in (self.root, self.root / "src"):
            for is_main_session in (True, False):
                guides = inject_guides.rules(folder, is_main_session)
                self.assertIn(inject_guides.SCALE.format(section=scale), guides)
                self.assertIn(inject_guides.text(f"{inject_guides.SOLUTIONS}#Design"), guides)
                for words in (LONG_TERM, MVP, inject_guides.MVP_ORIGIN, "A shop.", "## Notes"):
                    self.assertNotIn(words, guides)

    def test_a_scale_heading_that_holds_no_rules_replaces_nothing(self) -> None:
        for source in ("# Product\n\n## Scale\n\n## Notes\n\nNone.\n", "# Product\n\n```\n## Scale\n\nOne shop.\n```\n",
                       "# Product\n\n## Scale\n\n<!-- to\ndecide -->\n",
                       "# Product\n\n## Scale\n\n[NEEDS CLARIFICATION: How many shops? Recommended: [one](README.md)]\n",
                       "# Scale\n\n## Vision\n\nWeigh every parcel.\n"):
            with self.subTest(source=source):
                (self.root / "PRODUCT.md").write_text(source)
                self.assertIn(LONG_TERM, inject_guides.rules(self.root))

    def test_an_earlier_choice_of_mvp_holds_and_the_user_hears_where_it_goes(self) -> None:
        self.choose_mvp()
        guides = context("inject_guides.py", "SessionStart", self.root)
        self.assertIn(f"{MVP}\n\n{inject_guides.MVP_ORIGIN}", guides)
        self.assertNotIn(LONG_TERM, guides)
        subagent_guides = context("inject_guides.py", "SubagentStart", self.root)
        self.assertIn(MVP, subagent_guides)
        self.assertNotIn(inject_guides.MVP_ORIGIN, subagent_guides)

    def test_a_choice_in_the_settings_keeps_the_earlier_one_of_mvp(self) -> None:
        self.choose_mvp()
        choose(self.root, "commits", "off")
        self.assertIn(MVP, inject_guides.rules(self.root))


if __name__ == "__main__":
    unittest.main()
