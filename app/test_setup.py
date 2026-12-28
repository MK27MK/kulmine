"""The parts of kulmine a user sets up, on a throwaway project and computer: the state of each, the next one, and the skipped
ones. Run with `python3 -m unittest`."""

from __future__ import annotations

import contextlib
import io
import json
import os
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
import kb  # noqa: E402
import linear_headers  # noqa: E402
import settings  # noqa: E402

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
        """Give the user another computer, with no KB and no credential on it."""
        home = self.folder / name
        for patch in (mock.patch.object(kb, "CONFIG", home / "config.json"),
                      mock.patch.object(linear_headers, "KEYS", home / "linear.json"),
                      mock.patch.dict(os.environ, {**GIT_IDENTITY, "CLAUDE_CONFIG_DIR": str(home / "claude"),
                                                   "CLAUDE_CODE_REMOTE": "", "KULMINE_VERIFY": ""})):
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
        self.write("scheduled-tasks/shop/SKILL.md", f"Work in `{self.root}`. Follow /kulmine/{setup.MAINTENANCE_SKILL}.",
                   root=Path(os.environ["CLAUDE_CONFIG_DIR"]))

    def states(self, root: Path | None = None) -> dict[str, setup.State]:
        return setup.states(setup.Project(root or self.root))

    def statuses(self, root: Path | None = None) -> dict[str, str]:
        return {key: state.status for key, state in self.states(root).items()}

    def next_key(self, root: Path | None = None) -> str | None:
        return setup.snapshot(setup.Project(root or self.root))["next"]

    def action(self, key: str) -> dict:
        parts = setup.snapshot(setup.Project(self.root))["parts"]
        return next(part["action"] for part in parts if part["key"] == key)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        """The exit code of the command and its text, errors included."""
        terminal = io.StringIO()
        with contextlib.redirect_stdout(terminal), contextlib.redirect_stderr(terminal):
            exit_code = setup.main([*arguments, "--root", str(self.root)])
        return exit_code, terminal.getvalue()


class States(OnAThrowawayComputer):
    def test_a_new_project_lacks_everything_it_can_use(self) -> None:
        self.assertEqual(self.statuses(), {
            "product": MISSING, "design": MISSING, "verify": MISSING, "kb": MISSING, "linear": MISSING,
            "linear_sign_in": NOT_NEEDED, "languages": READY, "security": MISSING, "glossary": MISSING, "cloud": NOT_NEEDED,
            "private_folders": NOT_NEEDED, "kb_backup": NOT_NEEDED, "maintenance": MISSING})
        self.assertEqual(self.next_key(), "product")

    def test_a_project_with_every_part_has_no_next_one(self) -> None:
        self.set_up_project()
        self.set_up_computer()
        self.approve("PRODUCT.md", "DESIGN.md", "SECURITY.md", VERIFY_SKILL)
        self.assertEqual(set(self.statuses().values()), {READY})
        self.assertIsNone(self.next_key())

    def test_whoever_clones_a_ready_project_sees_only_their_own_parts(self) -> None:
        self.set_up_project()
        self.set_up_computer()
        self.use_computer("colleague's laptop")
        clone = self.folder / "clone"
        self.git("clone", "-q", str(self.root), str(clone))
        self.git("remote", "set-url", "origin", "https://github.com/example/shop.git", root=clone)
        missing_keys = [key for key, status in self.statuses(clone).items() if status == MISSING]
        self.assertEqual(missing_keys, ["kb", "linear_sign_in", "maintenance"])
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
        self.assertIsNone(self.next_key())
        # The title alone holds nothing to review.
        self.assertEqual(self.states()["product"].n_of_unapproved, 1)
        self.assertEqual(self.action("product"), {"words": "Review 1 section of PRODUCT.md", "actor": setup.USER,
                                                  "screen": "/context#PRODUCT.md"})
        printed_list = self.run_command()[1]
        self.assertIn("PRODUCT.md, 1 section to review", printed_list)
        self.assertIn("To review a file: kulmine review PRODUCT.md", printed_list)
        self.assertNotIn("Next:", printed_list)

    def test_a_new_term_of_the_glossary_waits_for_a_review(self) -> None:
        self.write("GLOSSARY.md", "# Glossary\n\n**Cart**: the lamps a buyer chose.\n")
        self.assertEqual(self.states()["glossary"].status, WRITTEN)
        self.assertIn("GLOSSARY.md, 1 term to review", self.run_command()[1])

    def test_the_next_part_waits_for_the_answers_to_the_open_questions(self) -> None:
        self.write("PRODUCT.md", "# Product\n\n## Users\n\n[NEEDS CLARIFICATION: Who buys? Recommended: hotels]\n\n"
                                 "## Scale\n\n[NEEDS CLARIFICATION: How many orders a day?]\n")
        self.assertEqual((self.states()["product"].status, self.next_key()), (WRITTEN, "product"))
        self.assertEqual(self.action("product"), {"words": "Answer 2 questions in PRODUCT.md", "actor": setup.USER, "screen": ""})
        printed_list = self.run_command()[1]
        self.assertIn("PRODUCT.md, 2 questions to answer", printed_list)
        self.assertIn('Ask the agent: "Help me answer 2 questions in PRODUCT.md"', printed_list)
        self.write("PRODUCT.md", "# Product\n\n## Users\n\nHotels.\n\n## Scale\n\nTen orders a day.\n")
        self.assertEqual((self.states()["product"].status, self.next_key()), (WRITTEN, "design"))
        self.approve("PRODUCT.md")
        self.assertEqual(self.states()["product"].status, READY)

    def test_a_file_that_quotes_the_mark_of_a_question_asks_none(self) -> None:
        self.write("PRODUCT.md", "# Product\n\nThe mark is `[NEEDS CLARIFICATION: …]`.\n\n```\n[NEEDS CLARIFICATION: Who?]\n```\n")
        self.assertEqual(self.states()["product"].n_of_open_questions, 0)

    def test_the_skill_that_writes_the_files_uses_the_mark_the_list_counts(self) -> None:
        self.assertRegex((setup.PLUGIN / "skills/project-files/SKILL.md").read_text(encoding="utf-8"), approvals.OPEN_QUESTION)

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

    def test_the_backup_misses_the_first_piece_the_notes_lack(self) -> None:
        self.write("Lamp.md", "A light.", root=self.notes)
        kb.save_config({"kb": str(self.notes)})
        self.assertIn("not under git", self.states()["kb_backup"].detail)
        self.git("init", "-q", "-b", "main", str(self.notes), root=self.folder)
        self.assertEqual(self.states()["kb_backup"], setup.State(MISSING, "Off"))
        kb.save_config({"kb": str(self.notes), "backup_minutes": 1})
        self.assertIn("stay on this computer", self.states()["kb_backup"].detail)
        self.git("remote", "add", "origin", "https://github.com/example/notes.git", root=self.notes)
        self.assertEqual(self.states()["kb_backup"], setup.State(READY, "Every 1 minute, to GitHub"))

    def test_a_cloud_session_leaves_out_the_parts_on_the_users_computer(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            state_by_key = self.statuses()
        self.assertEqual({state_by_key[part.key] for part in setup.PARTS if part.owner == setup.USER}, {NOT_NEEDED})
        self.assertEqual(state_by_key["product"], MISSING)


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

    def test_the_next_part_comes_after_the_skipped_ones(self) -> None:
        proposed_keys = []
        while key := self.next_key():
            proposed_keys.append(key)
            self.run_command("skip", key)
        self.assertEqual(proposed_keys, ["product", "design", "verify", "kb", "linear"])
        self.assertNotIn("Next:", self.run_command()[1])

    def test_a_part_the_user_set_up_after_skipping_it_has_its_own_state(self) -> None:
        self.run_command("skip", "product")
        self.write("PRODUCT.md", "# Product\n\n[NEEDS CLARIFICATION: Who buys?]\n")
        self.assertEqual((self.states()["product"].status, self.next_key()), (WRITTEN, "design"))
        self.assertIn("PRODUCT.md, 1 question to answer, skipped", self.run_command()[1])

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
        self.assertIn('Ask the agent: "Write PRODUCT.md"', short_list)
        self.assertIn("KB backup", self.run_command("--all")[1])

    def test_each_part_of_the_users_has_a_way_to_do_it(self) -> None:
        for key, way in (("kb", "Do it in the web app: kulmine open kb"), ("linear", 'Ask the agent: "Help me connect Linear"')):
            with self.subTest(key):
                self.assertEqual(setup.way_to(setup.action_of(setup.PART_BY_KEY[key], self.states()[key])), way)

    def test_a_program_reads_every_part_with_its_state(self) -> None:
        listed_parts = json.loads(self.run_command("--json")[1])["parts"]
        self.assertEqual([part["key"] for part in listed_parts], [part.key for part in setup.PARTS])
        for part in listed_parts:
            self.assertTrue(part["detail"] and part["benefit"].endswith(".") and part["action"]["words"], part["key"])

    def test_a_wrong_request_changes_nothing_and_says_why(self) -> None:
        exit_code, refusal = self.run_command("skip", "sales")
        self.assertEqual(exit_code, 1)
        self.assertIn("the parts are product, design", refusal)
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(setup.main(["--root", str(self.folder)]), 1)
        self.assertIn("not in a git repository", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
