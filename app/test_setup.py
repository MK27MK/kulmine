"""The parts of kulmine a user sets up, on a throwaway project and computer: the state of each, the next one, and the skipped
ones. Run with `python3 -m unittest`."""

from __future__ import annotations

import contextlib
import io
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import setup  # noqa: E402
from setup import MISSING, NOT_NEEDED, READY, SKIPPED, WRITTEN  # noqa: E402

import approvals  # noqa: E402
import desktop  # noqa: E402
import kb  # noqa: E402
import linear_headers  # noqa: E402
import personal_data  # noqa: E402
import settings  # noqa: E402
import switches  # noqa: E402

GIT_IDENTITY = {"GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@example.com",
                "GIT_COMMITTER_NAME": "Dev", "GIT_COMMITTER_EMAIL": "dev@example.com"}
VERIFY_SKILL = ".claude/skills/verify/SKILL.md"
LINEAR_CONFIG = {"tracker": {"kind": "linear", "team": "SHOP", "workspace": "shop"}}
LINEAR_SERVERS = {"mcpServers": {"linear-shop": {"type": "http", "url": "https://mcp.linear.app/mcp"}}}


class OnAThrowawayComputer(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.notes, self.root = self.folder / "Notes", self.folder / "shop"
        self.use_computer("laptop")
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("server.py", "print('open')")
        self.write("web/index.html", "<h1>Shop</h1>")

    def use_computer(self, name: str) -> None:
        """Give the user another Mac, with no KB and no credential on it."""
        home = self.folder / name
        self.applications = home / "Applications"
        for patch in (mock.patch.object(kb, "CONFIG", home / "config.json"),
                      mock.patch.object(linear_headers, "KEYS", home / "linear.json"),
                      mock.patch.object(personal_data, "WORDS_FILE", home / "private-words.txt"),
                      mock.patch.object(personal_data, "DECLINED_FILE", home / "declined-words.txt"),
                      mock.patch.object(desktop, "APPLICATIONS", (self.applications,)),
                      mock.patch.object(setup, "CLAUDE_APP_FOLDER", home / "Claude"),
                      mock.patch.object(sys, "platform", "darwin"),
                      mock.patch.dict(os.environ, {**GIT_IDENTITY, "CLAUDE_CONFIG_DIR": str(home / "claude"),
                                                   "CLAUDE_CODE_REMOTE": "", "KULMINE_STYLE": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *arguments: str, root: Path | None = None) -> None:
        subprocess.run(["git", "-C", str(root or self.root), *arguments], check=True, capture_output=True)

    def write(self, file: str, content: str | dict, root: Path | None = None) -> None:
        path = (root or self.root) / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def set_up_project(self) -> None:
        """Give the project every part it can have, committed."""
        for file in ("PRODUCT.md", "DESIGN.md", "SECURITY.md"):
            self.write(file, f"# {file}\n\n## Vision\n\nLamps made by hand.\n")
        self.write("GLOSSARY.md", "# Glossary\n")
        self.write(VERIFY_SKILL, "---\nname: verify\n---\n")
        self.write(".kulmine/config.json", LINEAR_CONFIG)
        self.write(".mcp.json", LINEAR_SERVERS)
        self.write("vendor/kulmine/README.md", "kulmine")
        self.git("remote", "add", "origin", "https://github.com/example/shop.git")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Shop")

    def approve(self, *files: str) -> None:
        store = approvals.Store(self.root)
        for file in files:
            store.approve({"path": file, "sections": {section["key"]: {"text": section["text"], "elements": None}
                                                      for section in store.file_status(file)}})

    def set_up_computer(self) -> None:
        """Give the user every part they can have on this computer."""
        self.write("Lamp.md", "A light.", root=self.notes)
        self.git("init", "-q", "-b", "main", str(self.notes), root=self.folder)
        self.git("remote", "add", "origin", "https://github.com/example/notes.git", root=self.notes)
        kb.save_config({"kb": str(self.notes), "backup_minutes": 10})
        linear_headers.write_keys({"shop": {"client_id": "test"}})
        personal_data.change_words(["Acme"])
        self.install_app()
        self.schedule_maintenance()

    def schedule_maintenance(self, **changes: object) -> None:
        """List a maintenance task of the project in the Claude app, with the changed fields."""
        prompt_file = self.folder / "scheduled-tasks" / "shop" / "SKILL.md"
        self.write(prompt_file.name, setup.MAINTENANCE_INVOCATION, root=prompt_file.parent)
        self.write("claude-code-sessions/account/organization/scheduled-tasks.json", {"scheduledTasks": [
            {"id": "shop", "enabled": True, "cwd": str(self.root), "filePath": str(prompt_file), **changes}]},
            root=setup.CLAUDE_APP_FOLDER)

    def install_app(self) -> None:
        information = self.applications / desktop.APP_NAME / "Contents" / "Info.plist"
        information.parent.mkdir(parents=True)
        information.write_bytes(plistlib.dumps({"CFBundleIdentifier": desktop.IDENTIFIER}))

    def states(self, root: Path | None = None) -> dict[str, setup.State]:
        return setup.states(setup.Project(root or self.root))

    def statuses(self, root: Path | None = None) -> dict[str, str]:
        return {key: state.status for key, state in self.states(root).items()}

    def snapshot(self) -> dict:
        return setup.snapshot(setup.Project(self.root))

    def next_step(self) -> dict | None:
        """The next step, as the places that need no other part ask for it."""
        project = setup.Project(self.root)
        step = setup.next_step(setup.states(project, setup.STEP_PARTS))
        self.assertEqual(step, setup.snapshot(project)["next"])
        return step

    def next_action(self) -> dict:
        return self.next_step()["action"]

    def action(self, key: str) -> dict:
        return next(part["action"] for part in self.snapshot()["parts"] if part["key"] == key)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        """The exit code of the command and its text, errors included."""
        terminal = io.StringIO()
        with contextlib.redirect_stdout(terminal), contextlib.redirect_stderr(terminal):
            exit_code = setup.main([*arguments, "--root", str(self.root)])
        return exit_code, terminal.getvalue()


class States(OnAThrowawayComputer):
    def test_a_new_project_lacks_everything_it_can_use(self) -> None:
        self.assertEqual(self.statuses(), {
            "product": MISSING, "design": MISSING, "verify": MISSING, "linear": MISSING, "languages": READY, "security": MISSING,
            "glossary": MISSING, "cloud": NOT_NEEDED, "kb": MISSING, "private_folders": NOT_NEEDED, "kb_backup": NOT_NEEDED,
            "linear_sign_in": NOT_NEEDED, "private_words": MISSING, "desktop": MISSING, "maintenance": MISSING})

    def test_a_project_with_every_part_has_nothing_to_propose(self) -> None:
        self.set_up_project()
        self.set_up_computer()
        self.approve("PRODUCT.md", "DESIGN.md", "SECURITY.md", VERIFY_SKILL)
        self.assertEqual(set(self.statuses().values()), {READY})
        self.assertIsNone(self.next_step())
        self.assertIsNone(self.snapshot()["suggestion"])

    def test_only_an_active_task_in_the_project_schedules_its_maintenance(self) -> None:
        self.schedule_maintenance()
        self.assertEqual(self.statuses()["maintenance"], READY)
        for changes in ({"enabled": False}, {"cwd": str(self.folder)}, {"filePath": str(self.folder / "deleted.md")},
                        {"cwd": None}):
            with self.subTest(changes=changes):
                self.schedule_maintenance(**changes)
                self.assertEqual(self.statuses()["maintenance"], MISSING)

    def test_whoever_clones_a_ready_project_sees_only_their_own_parts(self) -> None:
        self.set_up_project()
        self.set_up_computer()
        self.use_computer("colleague's laptop")
        clone = self.folder / "clone"
        self.git("clone", "-q", str(self.root), str(clone))
        self.git("remote", "set-url", "origin", "https://github.com/example/shop.git", root=clone)
        missing_keys = [key for key, status in self.statuses(clone).items() if status == MISSING]
        self.assertEqual(missing_keys, ["kb", "linear_sign_in", "private_words", "desktop", "maintenance"])
        self.assertEqual({setup.PART_BY_KEY[key].owner for key in missing_keys}, {setup.USER})

    def test_a_worktree_has_the_files_git_leaves_out_of_it(self) -> None:
        self.write(".gitignore", "PRODUCT.md\n.claude/\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Shop")
        self.write("PRODUCT.md", "# Product\n")
        self.write(VERIFY_SKILL, "---\nname: verify\n---\n")
        worktree = self.folder / "worktree"
        self.git("worktree", "add", "-q", "-b", "cart", str(worktree))
        state_by_key = self.statuses(worktree)
        self.assertEqual((state_by_key["product"], state_by_key["verify"]), (WRITTEN, WRITTEN))

    def test_the_verify_skill_of_one_app_of_the_repository_counts(self) -> None:
        app_skill = f"apps/cart/{VERIFY_SKILL}"
        self.write(app_skill, "---\nname: verify\n---\n")
        self.assertEqual((self.states()["verify"].status, self.states()["verify"].detail), (WRITTEN, app_skill))

    def test_a_project_without_interface_needs_no_design_rules(self) -> None:
        (self.root / "web" / "index.html").unlink()
        self.assertEqual(self.states()["design"].status, NOT_NEEDED)
        self.write("docs/index.html", "<h1>Manual</h1>")
        self.assertEqual(self.states()["design"].status, NOT_NEEDED)
        self.write("app/Cart.tsx", "export const Cart = () => null")
        self.assertEqual(self.states()["design"].status, MISSING)

    def test_a_written_file_waits_for_a_review_that_holds_nothing_back(self) -> None:
        self.set_up_project()
        self.set_up_computer()
        written_keys = [key for key, status in self.statuses().items() if status == WRITTEN]
        self.assertEqual(written_keys, ["product", "design", "verify", "security"])
        self.assertIsNone(self.next_step())
        # The title alone holds nothing to review.
        self.assertEqual(self.states()["product"].n_of_unapproved, 1)
        self.assertEqual(self.action("product"), {"words": "Review 1 section", "screen": "/context#PRODUCT.md", "request": ""})
        printed_list = self.run_command()[1]
        self.assertIn("PRODUCT.md, 1 section to review", printed_list)
        for file in ("PRODUCT.md", "DESIGN.md", "SECURITY.md", VERIFY_SKILL):
            self.assertIn(f"kulmine review {file}", printed_list)
        self.assertNotIn("Next:", printed_list)

    def test_a_new_term_of_the_glossary_waits_for_a_review(self) -> None:
        self.write("GLOSSARY.md", "# Glossary\n\n**Cart**: the lamps a buyer chose.\n")
        self.assertEqual(self.states()["glossary"].status, WRITTEN)
        self.assertIn("GLOSSARY.md, 1 term to review", self.run_command()[1])

    def test_a_file_with_open_questions_waits_for_the_answers_before_the_approval(self) -> None:
        self.write("PRODUCT.md", "# Product\n\n## Users\n\n[NEEDS CLARIFICATION: Who buys? Recommended: hotels]\n\n"
                                 "## Scale\n\n[NEEDS CLARIFICATION: How many orders a day?]\n")
        self.assertEqual(self.states()["product"].status, WRITTEN)
        self.assertEqual(self.action("product"), {"words": "Answer 2 questions", "screen": "", "request": "/kulmine:config product"})
        self.assertIn("PRODUCT.md, 2 questions to answer", self.run_command()[1])
        self.write("PRODUCT.md", "# Product\n\n## Users\n\nHotels.\n\n## Scale\n\nTen orders a day.\n")
        self.assertEqual(self.states()["product"].status, WRITTEN)
        self.approve("PRODUCT.md")
        self.assertEqual(self.states()["product"].status, READY)
        self.assertEqual(self.action("product")["words"], "Update")

    def test_a_file_that_quotes_the_mark_of_a_question_asks_none(self) -> None:
        self.write("PRODUCT.md", "# Product\n\nThe mark is `[NEEDS CLARIFICATION: …]`.\n\n```\n[NEEDS CLARIFICATION: Who?]\n```\n")
        self.assertEqual(self.states()["product"].n_of_open_questions, 0)

    def test_the_skill_that_writes_the_files_uses_the_mark_the_list_counts(self) -> None:
        self.assertRegex((setup.PLUGIN / "skills/config/project-files.md").read_text(encoding="utf-8"), approvals.OPEN_QUESTION)

    def test_the_languages_have_their_names(self) -> None:
        self.write(".kulmine/config.json", {"language": {"tracker": "it", "work": "sw"}})
        self.assertEqual(self.states()["languages"].detail,
                         "Issues in Italian, code and commits in sw, chat in the language you write in")

    def test_linear_misses_the_first_piece_the_project_lacks(self) -> None:
        for config, servers, phrase in (({"tracker": None}, {}, "No workspace"),
                                        ({"tracker": {"kind": "linear", "team": "SHOP"}}, {}, "Team SHOP has no workspace"),
                                        (LINEAR_CONFIG, {}, "lacks the server linear-shop")):
            with self.subTest(phrase):
                self.write(".kulmine/config.json", config)
                self.write(".mcp.json", servers)
                linear_state = self.states()["linear"]
                self.assertEqual(linear_state.status, MISSING)
                self.assertIn(phrase, linear_state.detail)

    def test_a_worktree_connected_to_linear_before_its_main_checkout_is_ready(self) -> None:
        self.write(".kulmine/config.json", LINEAR_CONFIG)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Shop")
        worktree = self.folder / "worktree"
        self.git("worktree", "add", "-q", "-b", "linear", str(worktree))
        self.write(".mcp.json", LINEAR_SERVERS, root=worktree)
        self.assertEqual((self.statuses()["linear"], self.statuses(worktree)["linear"]), (MISSING, READY))

    def test_the_sign_in_names_the_user_the_agent_writes_as(self) -> None:
        self.write(".kulmine/config.json", LINEAR_CONFIG)
        self.assertEqual(self.states()["linear_sign_in"], setup.State(MISSING, "This computer has no access to the workspace shop"))
        for credential, writer in (("lin_api_a", "you"), ({"client_id": "test"}, "its own user")):
            linear_headers.write_keys({"shop": credential})
            self.assertEqual(self.states()["linear_sign_in"], setup.State(READY, f"In shop the agent writes as {writer}"))

    def test_the_cloud_sessions_need_a_project_on_github_with_its_copy_of_kulmine(self) -> None:
        self.git("remote", "add", "origin", "https://github.com/example/shop.git")
        self.assertEqual(self.statuses()["cloud"], MISSING)
        self.write("vendor/kulmine/README.md", "kulmine")
        self.assertEqual(self.statuses()["cloud"], READY)
        self.write(".claude-plugin/plugin.json", {"name": "shop"})
        self.assertEqual(self.statuses()["cloud"], NOT_NEEDED)

    def test_the_desktop_app_is_there_once_installed_on_a_mac(self) -> None:
        self.assertEqual(self.action("desktop"), {"words": "Install the app", "screen": "/architecture#setup/desktop", "request": ""})
        self.install_app()
        self.assertEqual(self.states()["desktop"], setup.State(READY, str(self.applications / desktop.APP_NAME)))
        self.assertEqual(self.action("desktop")["words"], "")
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(self.states()["desktop"].status, NOT_NEEDED)

    def test_the_private_names_count_while_the_check_of_the_pushes_is_on(self) -> None:
        self.assertEqual(self.states()["private_words"].status, MISSING)
        personal_data.change_words(["Acme", "Borealis"])
        self.assertEqual(self.states()["private_words"], setup.State(READY, "2 names on your list"))
        switches.turn(self.root, "push_check", is_on=False)
        self.assertEqual(self.states()["private_words"].status, NOT_NEEDED)

    def test_the_backup_misses_the_first_piece_the_notes_lack(self) -> None:
        self.write("Lamp.md", "A light.", root=self.notes)
        kb.save_config({"kb": str(self.notes)})
        self.assertIn("not under git", self.states()["kb_backup"].detail)
        self.git("init", "-q", "-b", "main", str(self.notes), root=self.folder)
        self.assertEqual(self.states()["kb_backup"], setup.State(MISSING, "Off"))
        kb.save_config({"kb": str(self.notes), "backup_minutes": 1})
        self.assertEqual((self.states()["kb_backup"].status, self.states()["kb_backup"].detail),
                         (MISSING, "Every 1 minute, on this computer alone"))
        self.git("remote", "add", "origin", "https://github.com/example/notes.git", root=self.notes)
        self.assertEqual(self.states()["kb_backup"], setup.State(READY, "Every 1 minute, to GitHub"))

    def test_a_backup_on_this_computer_lacks_only_the_copy_on_github_until_the_user_declines_it(self) -> None:
        self.write("Lamp.md", "A light.", root=self.notes)
        self.git("init", "-q", "-b", "main", str(self.notes), root=self.folder)
        kb.save_config({"kb": str(self.notes), "backup_minutes": 10})
        for step in setup.STEPS:
            self.run_command("skip", step.key)
        self.assertEqual(self.snapshot()["suggestion"]["action"]["words"], "Copy the notes to GitHub")
        self.run_command("skip", "kb_backup")
        self.assertIsNone(self.snapshot()["suggestion"])
        self.assertEqual(self.states()["kb_backup"].status, READY)

    def test_a_cloud_session_leaves_out_the_parts_on_the_users_computer(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            state_by_key = self.statuses()
        self.assertEqual({state_by_key[part.key] for part in setup.PARTS if part.owner == setup.USER}, {NOT_NEEDED})
        self.assertEqual(state_by_key["product"], MISSING)


class NextStep(OnAThrowawayComputer):
    def test_the_first_step_names_the_parts_the_project_lacks(self) -> None:
        self.assertEqual(self.next_step(), {
            "key": "project", "owner": "project", "name": "Project files", "n_of_steps_left": 3,
            "action": {"words": "Prepare the project", "screen": "", "request": "/kulmine:config project"},
            "benefit": "The agent reads the code, writes the product direction, the design rules and the verify skill, and asks you "
                       "about the points the code leaves open."})
        self.write("PRODUCT.md", "# Product\n\n## Users\n\nHotels.\n")
        self.assertIn("writes the design rules and the verify skill,", self.next_step()["benefit"])

    def test_one_part_left_is_proposed_as_itself(self) -> None:
        self.set_up_project()
        (self.root / "DESIGN.md").unlink()
        self.assertEqual(self.next_action(), self.action("design"))
        self.assertEqual(self.next_action()["request"], "/kulmine:config design")

    def test_the_questions_of_the_first_step_come_before_the_second(self) -> None:
        self.set_up_project()
        question = "# {}\n\n## Vision\n\n[NEEDS CLARIFICATION: Who buys?]\n"
        self.write("PRODUCT.md", question)
        self.write("DESIGN.md", question)
        step = self.next_step()
        self.assertEqual((step["action"]["words"], step["benefit"]),
                         ("Answer 2 questions", "Your answers complete PRODUCT.md and DESIGN.md."))
        self.write("PRODUCT.md", "# Product\n\n## Vision\n\nHotels.\n")
        self.assertEqual(self.next_action(), {"words": "Answer 1 question", "screen": "", "request": "/kulmine:config design"})
        self.write("DESIGN.md", "# Design\n\n## Vision\n\nWood.\n")
        self.assertEqual(self.next_step()["key"], "kb")

    def test_a_choice_and_a_sign_in_open_their_screen(self) -> None:
        self.set_up_project()
        self.assertEqual((self.next_step()["key"], self.next_action()["screen"]), ("kb", "/kb#settings"))
        self.run_command("skip", "kb")
        self.assertEqual((self.next_step()["key"], self.next_action()["screen"]), ("linear_sign_in", "/architecture#setup/linear_sign_in"))

    def test_a_ready_project_gets_a_suggestion_with_its_reason_until_the_user_declines_it(self) -> None:
        self.write("web/Login.tsx", "export const Login = () => null")
        self.assertIsNone(self.snapshot()["suggestion"])
        for step in setup.STEPS:
            self.run_command("skip", step.key)
        self.assertEqual((self.snapshot()["suggestion"]["key"], self.snapshot()["suggestion"]["reason"]),
                         ("security", "web/Login.tsx deals with sign-ins, passwords or payments."))
        self.assertIn("Suggested: Write SECURITY.md. web/Login.tsx deals with", self.run_command()[1])
        self.assertNotIn("Suggested", self.run_command("skip", "security")[1])
        self.assertIsNone(self.snapshot()["suggestion"])
        self.write("Lamp.md", "A light.", root=self.notes)
        kb.save_config({**kb.read_config(), "kb": str(self.notes)})
        self.assertEqual(self.snapshot()["suggestion"]["key"], "kb_backup")


class SkippedParts(OnAThrowawayComputer):
    def test_a_skipped_part_is_saved_with_its_owner(self) -> None:
        self.write(".kulmine/config.json", {"language": {"tracker": "en"}})
        kb.save_config({"backup_minutes": 5})
        for key in ("product", "kb", "maintenance"):
            self.assertEqual(self.run_command("skip", key)[0], 0)
            self.assertEqual(self.states()[key].status, SKIPPED)
        self.assertEqual(settings.read_config(self.root), {"language": {"tracker": "en"}, "setup": {"skipped": ["product"]}})
        self.assertEqual(kb.read_config(), {"backup_minutes": 5, "setup": {
            "skipped": ["kb"], "skipped_by_project": {str(self.root): ["maintenance"]}}})
        for key in ("product", "kb", "maintenance"):
            self.run_command("restore", key)
        self.assertEqual(settings.read_config(self.root), {"language": {"tracker": "en"}})
        self.assertEqual(kb.read_config(), {"backup_minutes": 5})

    def test_the_next_step_comes_after_the_skipped_ones(self) -> None:
        proposed_steps = []
        while step := self.next_step():
            proposed_steps.append((step["key"], step["n_of_steps_left"]))
            self.run_command("skip", step["key"])
        self.assertEqual(proposed_steps, [("project", 3), ("kb", 2), ("linear", 1)])
        self.assertNotIn("Next:", self.run_command()[1])

    def test_a_skipped_step_leaves_the_parts_that_are_there(self) -> None:
        self.write("PRODUCT.md", "# Product\n\n## Users\n\nHotels.\n")
        self.assertIn("Design rules and Verify skill: kulmine proposes it no more", self.run_command("skip", "project")[1])
        self.assertEqual([key for key, state in self.states().items() if state.is_skipped], ["design", "verify"])
        self.assertIn("Design rules and Verify skill: kulmine proposes it again", self.run_command("restore", "project")[1])
        self.assertEqual(self.next_step()["key"], "project")

    def test_a_skipped_text_with_only_sections_to_review_says_so(self) -> None:
        self.write("PRODUCT.md", "# Product\n\n## Users\n\nHotels.\n")
        printed_list = self.run_command("skip", "product")[1]
        self.assertIn("Product direction: kulmine proposes it no more", printed_list)
        self.assertIn("PRODUCT.md, 1 section to review, proposed no more", printed_list)
        self.assertIn("Nothing to change.", self.run_command("skip", "product")[1])

    def test_a_part_the_user_set_up_after_skipping_it_has_its_own_state(self) -> None:
        self.run_command("skip", "product")
        self.write("PRODUCT.md", "# Product\n\n[NEEDS CLARIFICATION: Who buys?]\n")
        self.assertEqual(self.states()["product"].status, WRITTEN)
        self.assertNotIn("product", self.next_step()["benefit"])
        self.assertIn("PRODUCT.md, 1 question to answer, proposed no more", self.run_command()[1])

    def test_a_configuration_with_a_syntax_error_stays_as_it_is(self) -> None:
        for file, key in ((self.root / ".kulmine" / "config.json", "product"), (kb.CONFIG, "kb")):
            with self.subTest(key):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text('{"kb": "/Notes",}')
                exit_code, refusal = self.run_command("skip", key)
                self.assertEqual((exit_code, file.read_text()), (1, '{"kb": "/Notes",}'))
                self.assertIn(str(file), refusal)
                file.unlink()


class Command(OnAThrowawayComputer):
    def test_the_list_leaves_out_the_parts_without_a_use_here(self) -> None:
        exit_code, short_list = self.run_command()
        self.assertEqual(exit_code, 0)
        self.assertNotIn("KB backup", short_list)
        self.assertIn("Next: Prepare the project (3 steps left).", short_list)
        self.assertIn("Type in Claude Code: /kulmine:config project", short_list)
        self.assertIn("KB backup", self.run_command("--all")[1])

    def test_the_terminal_names_the_command_that_opens_a_screen(self) -> None:
        self.assertEqual(setup.way_to(setup.Action("Connect Linear", "/architecture#setup/linear")),
                         "Open its screen: kulmine open 'architecture#setup/linear'")

    def test_a_program_reads_every_part_with_its_state(self) -> None:
        listed_parts = json.loads(self.run_command("--json")[1])["parts"]
        self.assertEqual([part["key"] for part in listed_parts], [part.key for part in setup.PARTS])
        for part in listed_parts:
            self.assertTrue(part["detail"] and part["benefit"].endswith(".") and part["action"]["words"], part["key"])
            self.assertNotEqual(bool(part["action"]["screen"]), bool(part["action"]["request"]), part["key"])

    def test_a_wrong_request_changes_nothing_and_says_why(self) -> None:
        exit_code, refusal = self.run_command("skip", "sales")
        self.assertEqual(exit_code, 1)
        self.assertIn("the parts are product, design", refusal)
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(setup.main(["--root", str(self.folder)]), 1)
        self.assertIn("not in a git repository", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
