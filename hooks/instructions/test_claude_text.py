#!/usr/bin/env python3
"""Text stays out of each `CLAUDE.md`: the deny of an edit that brings it in, the move of one named file, and the list of the
files to move in every project. Run with `python3 -I -m unittest discover -s hooks/instructions`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE / "harness_files.py"
HOOK = HERE / "show_harness_rules.py"


class ClaudeTextCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_folder.cleanup)
        self.home = Path(temporary_folder.name).resolve()
        self.shop = self.home / "shop"
        self.git("init", "-q", "-b", "main", str(self.shop), folder=self.home)
        self.environment = {**os.environ, "HOME": str(self.home), "CLAUDE_PLUGIN_DATA": str(self.home / "plugin"),
                            "KULMINE_APP_HOME": str(self.home / "app")}
        self.environment.pop("CLAUDE_CONFIG_DIR", None)

    def git(self, *arguments: str, folder: Path | None = None) -> str:
        identity = ("-c", "user.name=Ada", "-c", "user.email=ada@example.com", "-c", "commit.gpgsign=false")
        return subprocess.run(["git", *identity, *arguments], cwd=folder or self.shop, capture_output=True, text=True, check=True).stdout

    def write(self, path: str, text: str, folder: Path | None = None) -> Path:
        file = (folder or self.shop) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def commit(self, folder: Path | None = None) -> None:
        self.git("add", "-A", folder=folder)
        self.git("commit", "-q", "-m", "Change the shop", folder=folder)

    def harness(self, *arguments: str, folder: Path | None = None) -> list[str]:
        return subprocess.run([sys.executable, str(HARNESS), "claude-md", *arguments], cwd=folder or self.shop, capture_output=True,
                              text=True, check=True, env=self.environment).stdout.splitlines()


class EditedClaudeFile(ClaudeTextCase):
    def setUp(self) -> None:
        super().setUp()
        self.deny_reason("AGENTS.md", session="s1", content="- Sell pears.\n")  # The rules come once, with this first edit.

    def deny_reason(self, path: str | Path, session: str = "s1", **tool_input: object) -> str | None:
        event = {"session_id": session, "cwd": str(self.shop), "hook_event_name": "PreToolUse",
                 "tool_name": "Write" if "content" in tool_input else "Edit", "tool_input": {"file_path": str(path), **tool_input}}
        printed_text = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True, check=True,
                                      env=self.environment).stdout
        return json.loads(printed_text)["hookSpecificOutput"]["permissionDecisionReason"] if printed_text else None

    def test_text_goes_to_the_agents_md_beside_it(self) -> None:
        for path in ("CLAUDE.md", "clients/fruit/CLAUDE.md"):
            deny_reason = self.deny_reason(path, content="# Shop\n\n- Sell pears.\n")
            self.assertIn(f"`{(self.shop / path).with_name('AGENTS.md')}`", deny_reason)
            self.assertIn("`@AGENTS.md`", deny_reason)
            self.assertNotIn("--move", deny_reason)

    def test_the_import_and_a_comment_go_through(self) -> None:
        self.assertIsNone(self.deny_reason("CLAUDE.md", content="@AGENTS.md\n"))
        self.assertIsNone(self.deny_reason("CLAUDE.md", content="<!-- Shared with every agent. -->\n@AGENTS.md\n"))
        self.assertIsNone(self.deny_reason(".claude/CLAUDE.md", content="@../AGENTS.md\n"))

    def test_an_edit_of_a_file_with_text_asks_for_the_move_of_that_text(self) -> None:
        claude_file = self.write("CLAUDE.md", "- Sell pears.\n- Weigh them.\n")
        edits = ({"old_string": "- Weigh them.", "new_string": "- Weigh them.\n- Wrap them."},
                 {"old_string": "pears", "new_string": "apples"})
        for edit in edits:
            self.assertIn(f"kulmine harness claude-md --move {claude_file}", self.deny_reason("CLAUDE.md", **edit))

    def test_an_edit_that_takes_text_out_goes_through(self) -> None:
        self.write("CLAUDE.md", "- Sell pears.\n- Weigh them.\n")
        self.assertIsNone(self.deny_reason("CLAUDE.md", old_string="- Weigh them.\n", new_string=""))
        self.assertIsNone(self.deny_reason("CLAUDE.md", old_string="- Sell pears.\n- Weigh them.\n", new_string="@AGENTS.md\n"))

    def test_the_first_edit_of_a_session_gets_the_place_and_the_rules_together(self) -> None:
        deny_reason = self.deny_reason("CLAUDE.md", session="s2", content="- Sell pears.\n")
        self.assertIn("AGENTS.md", deny_reason.partition("# Harness files")[0])
        self.assertIn("## Placement", deny_reason)
        self.assertIsNone(self.deny_reason("AGENTS.md", session="s2", content="- Sell pears.\n"))

    def test_private_copied_ignored_and_linked_files_stay_out(self) -> None:
        self.write(".gitignore", "notes/\n")
        self.write("docs/shop.md", "- Sell pears.\n")
        (self.shop / "docs" / "CLAUDE.md").symlink_to("shop.md")
        self.write("till/CLAUDE.md", "- Count the coins.\n")
        (self.shop / "till" / "AGENTS.md").symlink_to("CLAUDE.md")
        for path in ("CLAUDE.local.md", "vendor/till/CLAUDE.md", "docs/CLAUDE.md", "till/CLAUDE.md", "notes/CLAUDE.md", "docs/shop.md",
                     self.home / ".claude" / "CLAUDE.md"):
            self.assertIsNone(self.deny_reason(path, content="- Sell apples.\n"), path)

    def test_another_project_than_the_one_of_the_session_counts_too(self) -> None:
        blog = self.home / "blog"
        self.git("init", "-q", str(blog), folder=self.home)
        self.assertIn(str(blog / "AGENTS.md"), self.deny_reason(blog / "CLAUDE.md", content="- Write posts.\n"))

    def test_the_command_of_the_deny_moves_that_file_alone(self) -> None:
        self.write("clients/fruit/CLAUDE.md", "- Sell pears.\n")
        claude_file = self.write("CLAUDE.md", "- Run the tests.\n")
        self.assertEqual(self.harness("--move", str(claude_file), folder=self.home), ["CLAUDE.md -> AGENTS.md"])
        self.assertEqual((self.shop / "AGENTS.md").read_text(), "- Run the tests.\n")
        self.assertEqual(self.harness(), ["clients/fruit/CLAUDE.md"])


class EveryProject(ClaudeTextCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("CLAUDE.md", "- Run the tests.\n")
        self.write("clients/fruit/CLAUDE.md", "- Sell pears.\n")
        self.write("vendor/till/CLAUDE.md", "- Count the coins.\n")
        self.write("docs/AGENTS.md", "- Write in English.\n")
        (self.shop / "docs" / "CLAUDE.md").symlink_to("AGENTS.md")
        self.commit()
        self.know(self.shop)

    def know(self, *projects: Path) -> None:
        self.write("app/projects.json", json.dumps({"roots": list(map(str, projects))}), folder=self.home)

    def verdict_by_path(self) -> dict[str, str]:
        listed_files = [line.split("\t") for line in self.harness("--everywhere", folder=self.home)]
        return {str(Path(project, path).relative_to(self.home)): verdict for project, path, verdict in listed_files}

    def test_the_list_has_the_text_of_every_known_project(self) -> None:
        blog, empty_project = self.home / "blog", self.home / "empty"
        for project in (blog, empty_project):
            self.git("init", "-q", "-b", "master", str(project), folder=self.home)
        self.write("CLAUDE.md", "- Write posts.\n", folder=blog)
        self.commit(folder=blog)
        self.know(self.shop, blog, empty_project, self.home / "gone")
        self.assertEqual(self.verdict_by_path(), {
            "blog/CLAUDE.md": "move: on a branch cut from master", "shop/CLAUDE.md": "move: on a branch cut from main",
            "shop/clients/fruit/CLAUDE.md": "move: on a branch cut from main"})

    def test_the_text_comes_from_the_default_branch(self) -> None:
        self.git("switch", "-q", "-c", "badge")
        self.write("cart/CLAUDE.md", "- Add a badge.\n")
        self.commit()
        self.assertEqual(set(self.verdict_by_path()), {"shop/CLAUDE.md", "shop/clients/fruit/CLAUDE.md"})

    def test_a_remote_ahead_of_the_local_branch_is_the_place_to_start_from(self) -> None:
        clone = self.home / "clone"
        self.git("clone", "-q", str(self.shop), str(clone), folder=self.home)
        self.know(clone)
        self.assertEqual(self.verdict_by_path()["clone/CLAUDE.md"], "move: on a branch cut from main")
        self.write("README.md", "# Shop\n")
        self.commit()
        self.git("fetch", "-q", folder=clone)
        self.assertEqual(self.verdict_by_path()["clone/CLAUDE.md"], "move: on a branch cut from origin/main")

    def test_a_file_with_uncommitted_changes_is_left_alone(self) -> None:
        self.write("CLAUDE.md", "- Run the tests twice.\n")
        self.write("clients/fruit/AGENTS.md", "- Weigh the pears.\n")
        reason = f"leave: uncommitted changes in {self.shop}"
        self.assertEqual(self.verdict_by_path(), {"shop/CLAUDE.md": reason, "shop/clients/fruit/CLAUDE.md": reason})

    def test_uncommitted_approvals_hold_the_file_they_name(self) -> None:
        self.write(".kulmine/approvals.json", json.dumps({"files": {"CLAUDE.md": {}}}))
        self.commit()
        self.write(".kulmine/approvals.json", json.dumps({"files": {"CLAUDE.md": {}, "README.md": {}}}))
        self.assertEqual(self.verdict_by_path(), {"shop/CLAUDE.md": f"leave: uncommitted changes in {self.shop}",
                                                  "shop/clients/fruit/CLAUDE.md": "move: on a branch cut from main"})

    def test_a_file_the_session_of_a_worktree_changes_is_left_alone(self) -> None:
        worktree = self.home / "badge"
        self.git("worktree", "add", "-q", "-b", "badge", str(worktree))
        self.write("CLAUDE.md", "- Run the tests twice.\n", folder=worktree)
        self.assertEqual(self.verdict_by_path()["shop/CLAUDE.md"], f"leave: uncommitted changes in {worktree}")
        self.commit(folder=worktree)
        self.assertEqual(self.verdict_by_path()["shop/CLAUDE.md"], f"leave: the commits of {worktree} change it too")
        self.assertEqual(self.verdict_by_path()["shop/clients/fruit/CLAUDE.md"], "move: on a branch cut from main")

    def test_a_move_that_waits_on_a_branch_happens_once(self) -> None:
        worktree = self.home / "move"
        self.git("worktree", "add", "-q", "-b", "agents-md", str(worktree), "main")
        self.assertEqual(self.harness("--move", "CLAUDE.md", folder=worktree), ["CLAUDE.md -> AGENTS.md"])
        self.commit(folder=worktree)
        self.git("worktree", "remove", str(worktree))
        self.assertEqual(self.verdict_by_path(), {"shop/CLAUDE.md": "leave: the branch agents-md already moves it",
                                                  "shop/clients/fruit/CLAUDE.md": "move: on a branch cut from main"})
        self.git("merge", "-q", "agents-md")
        self.assertEqual(set(self.verdict_by_path()), {"shop/clients/fruit/CLAUDE.md"})

    def test_text_added_while_a_move_waits_is_still_to_move(self) -> None:
        self.git("switch", "-q", "-c", "agents-md")
        self.harness("--move", "CLAUDE.md")
        self.commit()
        self.git("switch", "-q", "main")
        self.write("CLAUDE.md", "- Run the tests.\n- Weigh the pears.\n")
        self.commit()
        self.assertEqual(self.verdict_by_path()["shop/CLAUDE.md"], "move: on a branch cut from main")

    def test_an_old_branch_from_before_the_text_moves_nothing(self) -> None:
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.commit()
        self.git("branch", "old")
        self.write("CLAUDE.md", "- Run the tests.\n")
        self.commit()
        self.assertEqual(self.verdict_by_path()["shop/CLAUDE.md"], "move: on a branch cut from main")


if __name__ == "__main__":
    unittest.main()
