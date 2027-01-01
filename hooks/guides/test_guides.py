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
from switches import turn  # noqa: E402

REPLIES, TEXT_RULES = inject_guides.REPLIES, (inject_guides.WRITING, inject_guides.NAMING)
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
        commit_rules = inject_guides.chosen_rules(inject_guides.COMMITS, "branch")
        self.assertNotIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))
        (self.root / ".git").mkdir()
        self.assertIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))
        self.assertNotIn(commit_rules, context("inject_guides.py", "SubagentStart", self.root))
        turn(self.root, "commits", is_on=False)
        self.assertNotIn(commit_rules, context("inject_guides.py", "SessionStart", self.root))

    def test_turning_commits_off_or_on_reaches_an_open_session_once(self) -> None:
        (self.root / ".git").mkdir()
        context("inject_guides.py", "SessionStart", self.root)
        for is_on, words in ((False, "Commit only when the user asks"), (True, inject_guides.chosen_rules(inject_guides.COMMITS, "branch"))):
            turn(self.root, "commits", is_on)
            self.assertIn(words, context("inject_guides.py", "UserPromptSubmit", self.root))
            self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")
        turn(self.root, "commits", is_on=False)
        (self.root / ".git").rmdir()
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")

    def test_a_session_whose_choice_cannot_be_remembered_hears_no_switch(self) -> None:
        (self.root / ".git").mkdir()
        blocked = self.root / "blocked"
        blocked.write_text("a file where the plugin's data folder should be")
        turn(self.root, "commits", is_on=False)
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root, data_folder=blocked), "")

    def test_a_project_that_turned_the_writing_rules_off_gets_no_rules_on_texts_and_names(self) -> None:
        for event in ("SessionStart", "SubagentStart"):
            self.assertIn("# Names in code", context("inject_guides.py", event, self.root, "writing"))
        turn(self.root, "writing_checks", is_on=False)
        self.assertEqual(run_hook("inject_guides.py", "SessionStart", self.root, "writing"), "")

    def test_an_agent_reads_the_rules_without_their_ids(self) -> None:
        for source in (REPLIES, *TEXT_RULES, inject_guides.COMMITS):
            with self.subTest(source):
                self.assertEqual(hook_rules.ID.findall(inject_guides.text(source)), [])
                self.assertEqual(inject_guides.text(source).count("\n"), hook_rules.source_text(source).count("\n"))

    def test_a_project_that_turned_the_notes_off_gets_no_guide_on_the_kb(self) -> None:
        kb_guide = inject_guides.text(inject_guides.KB)
        self.assertIn(kb_guide, inject_guides.rules(self.root))
        turn(self.root, "kb_notes", is_on=False)
        self.assertNotIn(kb_guide, context("inject_guides.py", "SessionStart", self.root))
        turn(self.root, "kb_notes", is_on=True)
        self.assertIn(kb_guide, context("inject_guides.py", "UserPromptSubmit", self.root))
        turn(self.root, "kb_notes", is_on=False)
        self.assertIn('"User\'s knowledge base (KB)". From this message on, work as if you had never read them.',
                      context("inject_guides.py", "UserPromptSubmit", self.root))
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


class WorkPlaceTest(Project):
    def setUp(self) -> None:
        super().setUp()
        (self.root / ".git").mkdir()

    def places_in(self, guides: str) -> set[str]:
        return {line for line in guides.splitlines() if line in ("## Branch", "## Worktree", "## Main")}

    def test_the_session_gets_the_section_of_the_projects_choice_and_hears_another_once(self) -> None:
        self.assertEqual(self.places_in(context("inject_guides.py", "SessionStart", self.root)), {"## Branch"})
        for option, section in (("main", "## Main"), ("worktree", "## Worktree"), ("branch", "## Branch")):
            choose(self.root, "work_place", option)
            self.assertEqual(self.places_in(context("inject_guides.py", "SessionStart", self.root)), {section})
            choose(self.root, "work_place", "main" if option != "main" else "branch")
            guide = context("inject_guides.py", "UserPromptSubmit", self.root)
            self.assertIn("replace the earlier ones", guide)
            self.assertEqual(self.places_in(guide), {"## Main" if option != "main" else "## Branch"})
            self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")

    def test_a_session_older_than_the_setting_hears_only_a_choice(self) -> None:
        memory = self.root / "plugin-data" / "commits" / "s1"
        memory.parent.mkdir(parents=True)
        memory.write_text("on")
        self.assertEqual(run_hook("inject_guides.py", "UserPromptSubmit", self.root), "")
        choose(self.root, "work_place", "main")
        self.assertEqual(self.places_in(context("inject_guides.py", "UserPromptSubmit", self.root)), {"## Main"})


class HookTexts(Project):
    """A project under git, with a tracker and a KB, and the texts the hooks add there for the agent."""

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

    def hook_texts(self, event: str, is_cloud: bool = False, script: str = "", **fields: object) -> list[str]:
        """The texts of every hook of an event, or of the ones that run `script`. `fields` go into the payload of the event."""
        env = {name: setting for name, setting in os.environ.items() if not name.startswith(("KULMINE_", "CLAUDE"))}
        env.update(CLAUDE_PLUGIN_ROOT=str(inject_guides.ROOT), CLAUDE_PLUGIN_DATA=str(self.root / "data"),
                   HOME=str(self.root), KULMINE_CONFIG_HOME=str(self.root), CLAUDE_CODE_REMOTE=str(is_cloud).lower(),
                   CLAUDE_ENV_FILE=str(self.root / "session-env"))
        payload = json.dumps({"hook_event_name": event, "cwd": str(self.shop), "session_id": "s1", "agent_id": "a1",
                              "agent_type": "general-purpose", "transcript_path": str(self.root / "transcript.jsonl"), **fields})
        texts = []
        for command in (hook["command"] for entry in HOOKS_BY_EVENT[event] for hook in entry["hooks"] if script in hook["command"]):
            printed_json = subprocess.run(command, shell=True, input=payload, env=env, cwd=self.shop, capture_output=True,
                                          text=True, check=True).stdout
            hook_output = json.loads(printed_json or "{}")
            texts += [hook_output.get("systemMessage", ""),
                      hook_output.get("hookSpecificOutput", {}).get("additionalContext", "")]
        return texts


class StartTextsTest(HookTexts):
    """The texts all the hooks of an event add for the agent, with every part on and each text at its longest."""

    def test_each_agent_gets_its_rules_whole(self) -> None:
        guides = [inject_guides.JUDGMENT, inject_guides.KB, *TEXT_RULES, *(f"{inject_guides.SOLUTIONS}#{heading}" for heading in (
            "Request", "Faults", "Design", inject_guides.MVP))]
        commits = inject_guides.COMMITS
        for event, is_cloud, rule_files in (("SessionStart", False, [*guides, commits, REPLIES]),
                                            ("SessionStart", True, [*guides, commits, REPLIES]),
                                            ("SubagentStart", False, guides),
                                            ("SubagentStart", True, [*guides, REPLIES])):
            with self.subTest(event=event, is_cloud=is_cloud):
                texts = self.hook_texts(event, is_cloud)
                text_by_file = {rule_file: inject_guides.text(rule_file) for rule_file in (*guides, REPLIES)}
                text_by_file[commits] = inject_guides.chosen_rules(commits, "branch")
                arrived_files = {rule_file for rule_file, rules in text_by_file.items() if any(rules in text for text in texts)}
                self.assertEqual(arrived_files, set(rule_files))
                self.assertEqual(inject_guides.chosen_rules(inject_guides.MANUAL_STEPS, "adaptive") in texts, event == "SessionStart")
                self.assertTrue(any("Linear is not connected" in text for text in texts))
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
        for is_on in (True, False):
            with self.subTest(is_everything_on=is_on):
                (self.root / "session-env").unlink(missing_ok=True)
                turn(self.shop, "all", is_on)
                self.hook_texts("SessionStart", is_cloud=True)
                shell = subprocess.run(["sh", "-c", '. "$0"; command -v kulmine', str(self.root / "session-env")],
                                       env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
                self.assertEqual(shell.stdout.strip(), str(inject_guides.ROOT / "bin" / "kulmine"))


class DisabledGuidesTest(HookTexts):
    """Each guide on its own switch, in the texts of the hooks that load the guides."""

    def guide_texts(self, event: str) -> list[str]:
        return self.hook_texts(event, script="inject_guides.py")

    def guides_in(self, texts: list[str]) -> set[str]:
        """The guides whose rules the texts hold, each told by its title."""
        return {guide for group in inject_guides.GUIDES_BY_GROUP.values() for guide in group
                if any(inject_guides.text(guide).partition("\n")[0] in text.splitlines() for text in texts)}

    def test_a_disabled_guide_stays_out_of_new_sessions_and_subagents(self) -> None:
        guides = self.guides_in(self.guide_texts("SessionStart"))
        self.assertEqual(guides, {guide for group in inject_guides.GUIDES_BY_GROUP.values() for guide in group})
        for guide in sorted(guides):
            with self.subTest(guide):
                turn(self.shop, guide, is_on=False)
                self.assertEqual(self.guides_in(self.guide_texts("SessionStart")), guides - {guide})
                self.assertNotIn(guide, self.guides_in(self.guide_texts("SubagentStart")))
                turn(self.shop, guide, is_on=True)

    def test_an_open_session_hears_once_of_each_guide_that_goes_off_or_comes_back(self) -> None:
        self.guide_texts("SessionStart")
        for key in ("rules/judgment.md", "rules/replies.md", "part:manual-steps", "writing_checks", "layer:interaction", "all"):
            with self.subTest(key):
                turn(self.shop, key, is_on=False)
                self.assertTrue(any("work as if you had never read" in text for text in self.guide_texts("UserPromptSubmit")))
                self.assertFalse(any("disabled these guides" in text for text in self.guide_texts("UserPromptSubmit")))
                turn(self.shop, key, is_on=True)
                self.assertTrue(self.guides_in(self.guide_texts("UserPromptSubmit")))
                self.assertEqual(self.guides_in(self.guide_texts("UserPromptSubmit")), set())

    def test_every_guide_that_comes_back_at_once_arrives_whole(self) -> None:
        (self.shop / "PRODUCT.md").write_text("# Product\n\n## Scale\n\n" + "Build for one shop, with room for ten.\n" * 500)
        turn(self.shop, "all", is_on=False)
        self.assertEqual(self.guides_in(self.guide_texts("SessionStart")), set())
        turn(self.shop, "all", is_on=True)
        texts = self.guide_texts("UserPromptSubmit")
        self.assertEqual(self.guides_in(texts), {guide for group in inject_guides.GUIDES_BY_GROUP.values() for guide in group})
        self.assertLessEqual(max(map(len, texts)), TEXT_LIMIT_CHARACTERS)

    def test_the_guides_name_the_disabled_skills_an_agent_should_do_without(self) -> None:
        self.assertFalse(any("Where a guide names one" in text for text in self.guide_texts("SessionStart")))
        for key in ("skills/pages/SKILL.md", "part:verifier", "skills/config/issues.md"):
            turn(self.shop, key, is_on=False)
        names = "`skills/config/issues.md`, `kulmine:pages`, `kulmine:verifier`"
        for event in ("SessionStart", "SubagentStart"):
            sentence = next(text for text in self.hook_texts(event) if "Where a guide names one" in text)
            self.assertEqual(set(names.split(", ")), {name for name in names.split(", ") if name in sentence})


class OpenSessionTest(HookTexts):
    """The pieces the user turns on or off while a session is open, for each kind: a skill, a subagent and a file inside a skill."""

    KEYS = ("skills/pages/SKILL.md", "agents/verifier.md", "skills/config/issues.md")
    NAMES = ("`kulmine:pages`", "`kulmine:verifier`", "`skills/config/issues.md`")

    def news(self, event: str = "UserPromptSubmit", **fields: object) -> str:
        """The words on disabled and enabled pieces an event brings."""
        texts = self.hook_texts(event, script="inject_guides.py", **fields)
        return "\n".join(line for text in texts for line in text.splitlines() if "of kulmine" in line)

    def turn_all(self, is_on: bool) -> None:
        for key in self.KEYS:
            turn(self.shop, key, is_on)

    def assert_told_once(self, words: str, news: str) -> None:
        for name in self.NAMES:
            self.assertIn(name, next(line for line in news.splitlines() if words in line))
        self.assertEqual(self.news(), "")

    def test_a_session_that_started_without_a_piece_hears_that_it_came_back(self) -> None:
        self.turn_all(is_on=False)
        self.assertIn("disabled these pieces", self.news("SessionStart", source="startup"))
        self.assertEqual(self.news(), "")
        self.turn_all(is_on=True)
        news = self.news()
        self.assertNotIn("disabled these pieces", news)
        self.assert_told_once("enabled these pieces", news)

    def test_an_open_session_hears_of_a_piece_that_goes_off_and_comes_back(self) -> None:
        self.assertEqual(self.news("SessionStart", source="startup"), "")
        for _ in range(2):
            self.turn_all(is_on=False)
            self.assert_told_once("disabled these pieces", self.news())
            self.turn_all(is_on=True)
            self.assert_told_once("enabled these pieces", self.news())

    def test_a_session_the_user_resumes_hears_the_changes_made_while_it_was_closed(self) -> None:
        self.turn_all(is_on=False)
        self.news("SessionStart", source="startup")
        self.turn_all(is_on=True)
        turn(self.shop, "rules/judgment.md", is_on=False)
        news = self.news("SessionStart", source="resume")
        self.assertIn('disabled these guides of kulmine for this project: "Judgment"', news)
        self.assert_told_once("enabled these pieces", news)
        self.assertEqual(self.news("SessionStart", source="resume"), "")
        turn(self.shop, "rules/judgment.md", is_on=True)
        self.turn_all(is_on=False)
        news = self.news("SessionStart", source="resume")
        self.assertIn("enabled these rules", news)
        self.assert_told_once("disabled these pieces", news)

    def test_a_copy_of_a_session_hears_the_whole_state(self) -> None:
        turn(self.shop, "rules/judgment.md", is_on=False)
        turn(self.shop, "skills/pages/SKILL.md", is_on=False)
        news = self.news("SessionStart", source="fork")
        for words in ('disabled these guides of kulmine for this project: "Judgment"', "`kulmine:pages`", "Every other piece of kulmine is enabled"):
            self.assertIn(words, news)
        self.assertEqual(self.news(), "")

    def test_a_refusal_alone_makes_the_session_hear_of_the_return(self) -> None:
        self.news("SessionStart", source="startup")
        calls = (("Skill", {"skill": "kulmine:pages"}), ("Agent", {"subagent_type": "kulmine:verifier"}),
                 ("Read", {"file_path": str(inject_guides.ROOT / "skills/config/issues.md")}))
        for agent_id, is_told in (("a1", False), (None, True)):
            self.turn_all(is_on=False)
            for tool_name, tool_input in calls:
                self.hook_texts("PreToolUse", script="block_disabled_pieces.py", tool_name=tool_name, tool_input=tool_input, agent_id=agent_id)
            self.turn_all(is_on=True)
            with self.subTest(is_told=is_told):
                if is_told:
                    self.assert_told_once("enabled these pieces", self.news())
                else:
                    self.assertEqual(self.news(), "")

    def test_a_new_session_with_everything_off_hears_nothing(self) -> None:
        turn(self.shop, "all", is_on=False)
        self.assertEqual("".join(self.hook_texts("SessionStart", script="inject_guides.py", source="startup")), "")
        self.assertEqual("".join(self.hook_texts("UserPromptSubmit", script="inject_guides.py")), "")

    def test_the_news_leaves_the_guides_whole(self) -> None:
        (self.shop / "PRODUCT.md").write_text("# Product\n\n## Scale\n\n" + "Build for one shop, with room for ten.\n" * 500)
        turn(self.shop, "all", is_on=False)
        self.hook_texts("SessionStart", source="startup")
        turn(self.shop, "all", is_on=True)
        texts = self.hook_texts("SessionStart", source="resume")
        self.assertIn("enabled these pieces", "".join(texts))
        self.assertLessEqual(max(map(len, texts)), TEXT_LIMIT_CHARACTERS)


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
        turn(self.root, "commits", is_on=False)
        self.assertIn(MVP, inject_guides.rules(self.root))


if __name__ == "__main__":
    unittest.main()
