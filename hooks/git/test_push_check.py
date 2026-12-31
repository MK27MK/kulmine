#!/usr/bin/env python3
"""The check for personal data before a push: real pushes between throwaway repositories, with invented data. Run with
`python3 -I -m unittest discover -s hooks/git`.

The invented addresses and secrets are put together at run time, so this file passes the check when kulmine is pushed."""

from __future__ import annotations

import json
import os
import pty
import stat
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import check_push  # noqa: E402
import personal_data  # noqa: E402
import privacy  # noqa: E402
from switches import turn  # noqa: E402

ADDRESS = "@".join(("jane.roe", "roe-family.net"))
PUBLIC_ADDRESS = "123+jane@users.noreply.github.com"
TOKEN = "ghp_" + "a1B2c3D4e5F6" * 3
PRIVATE_KEY = " ".join(("-----BEGIN OPENSSH", "PRIVATE KEY-----"))
RANDOM = "q7Zx9Lm2Vt4Kp8Rw1Ny6"
NOBODY = "0" * 40


def kinds(line: str, words: tuple[str, ...] = (), home: str = "/Users/jane") -> list[str]:
    return [match.kind for match in personal_data.PersonalData(words, Path(home)).found_in(line)]


class Repository(unittest.TestCase):
    """The shop's repository, with its first commit on a public remote and the check installed."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.home = self.base / "jane"
        self.home.mkdir()
        self.config = self.base / "config"
        self.env = {name: setting for name, setting in os.environ.items()
                    if not name.startswith(("GIT_", "KULMINE_", "CLAUDE", "XDG_"))}
        self.env.update({"HOME": str(self.home), "KULMINE_CONFIG_HOME": str(self.config), "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_CONFIG_GLOBAL": os.devnull, "GIT_EDITOR": "true"})
        self.root, self.remote = self.base / "shop", self.base / "shop.git"
        self.git("init", "-q", "--bare", str(self.remote), folder=self.base)
        self.git("init", "-q", "-b", "main", str(self.root), folder=self.base)
        for key, setting in (("user.name", "Jane"), ("user.email", PUBLIC_ADDRESS), ("remote.origin.url", str(self.remote)),
                             ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
                             ("remote.origin.kulmine-public", "true")):
            self.git("config", key, setting)
        self.commit("cart.py", "total = 0\n")
        self.git("push", "-q", "origin", "main")

    def run_git(self, *arguments: str, folder: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *arguments], cwd=folder or self.root, env=self.env, capture_output=True, text=True)

    def git(self, *arguments: str, folder: Path | None = None) -> str:
        completed = self.run_git(*arguments, folder=folder)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout.strip()

    def commit(self, name: str, text: str, message: str = "Change the cart", *options: str) -> str:
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", message, *options)
        return self.git("rev-parse", "HEAD")[:8]

    def start_session(self, folder: Path | None = None) -> dict:
        started = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "run_hook.py"), "git/install_push_check.py"],
                                 input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(folder or self.root)}),
                                 cwd=folder or self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual((started.returncode, started.stderr), (0, ""))
        return json.loads(started.stdout or "{}")

    def push(self, *arguments: str) -> tuple[bool, str]:
        """Whether git pushed, with the lines the user reads."""
        pushed = self.run_git("push", "-q", *(arguments or ("origin", "main")))
        return pushed.returncode == 0, pushed.stderr

    def assert_stopped(self, *places: str, pushed: tuple[bool, str] | None = None) -> str:
        went_through, printed = pushed or self.push()
        self.assertFalse(went_through, printed)
        for place in ("push stopped", *places):
            self.assertIn(place, printed)
        return printed

    def privacy(self, *arguments: str, answers: str | None = None) -> tuple[int, str]:
        """Run `kulmine privacy`; with `answers`, in a terminal where the user types them."""
        command = [sys.executable, str(PLUGIN / "bin" / "kulmine"), "privacy", *arguments]
        if answers is None:
            completed = subprocess.run(command, cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                                       text=True)
            return completed.returncode, completed.stdout + completed.stderr
        try:
            controller, terminal = pty.openpty()
        except OSError as error:
            self.skipTest(f"{error}: the Claude Code sandbox gives no terminal, so run this test outside it")
        os.write(controller, answers.encode())
        completed = subprocess.run(command, cwd=self.root, env=self.env, stdin=terminal, capture_output=True, text=True)
        os.close(terminal)
        os.close(controller)
        return completed.returncode, completed.stdout + completed.stderr


class Pushes(Repository):
    def setUp(self) -> None:
        super().setUp()
        self.start_session()

    def test_a_clean_push_says_so_in_one_line(self) -> None:
        self.privacy("words", "add", "Acme")
        self.commit("cart.py", "total = 1\n")
        went_through, printed = self.push()
        self.assertTrue(went_through, printed)
        self.assertRegex(printed, r"\Akulmine: no personal data in the 1 new commit for \S+\.\n\Z")

    def test_a_clean_push_reminds_of_an_empty_list(self) -> None:
        self.commit("cart.py", "total = 1\n")
        self.assertIn("privacy words suggest", self.push()[1])

    def test_a_private_address_in_a_file(self) -> None:
        sha = self.commit("docs/team.md", f"# Team\n\nWrite to {ADDRESS}.\n")
        self.assert_stopped("private email address", ADDRESS, f"{sha}  docs/team.md:3")

    def test_a_private_address_as_author_and_as_committer(self) -> None:
        by_author = self.commit("cart.py", "total = 1\n", "Add", f"--author=Jane <{ADDRESS}>")
        self.git("config", "user.email", ADDRESS)
        by_committer = self.commit("cart.py", "total = 2\n", "Add", f"--author=Jane <{PUBLIC_ADDRESS}>")
        printed = self.assert_stopped(f"{by_author}  author", f"{by_committer}  committer", "--reset-author")
        self.assertNotIn(f"{by_author}  committer", printed)

    def test_personal_data_in_a_message(self) -> None:
        self.privacy("words", "add", "Acme Corp")
        sha = self.commit("cart.py", "total = 1\n", f"Add a cart\n\nAs acme-corp asked.\nCo-authored-by: Jane <{ADDRESS}>")
        self.assert_stopped("word of your list: Acme Corp", f"{sha}  message, line 3", f"{sha}  message, line 4")

    def test_a_secret_is_never_printed_in_full(self) -> None:
        sha = self.commit("settings.py", f'TOKEN = "{TOKEN}"\napi_key = "{RANDOM}"\n')
        self.commit("id", f"{PRIVATE_KEY}\n")
        printed = self.assert_stopped("secret: ghp_…", f"{sha}  settings.py:1", f"{sha}  settings.py:2", "id:1")
        self.assertNotIn(TOKEN[:12], printed)
        self.assertNotIn(RANDOM[:8], printed)

    def test_a_path_of_the_home_folder(self) -> None:
        sha = self.commit("run.sh", f"cd {self.home}/code\n")
        self.assert_stopped("path of your home folder", f"{sha}  run.sh:1")

    def test_a_word_in_a_file_name_and_in_a_branch_name(self) -> None:
        self.privacy("words", "add", "acme")
        self.git("switch", "-q", "-c", "acme-logo")
        sha = self.commit("clients/acme.md", "A client\n")
        self.assert_stopped(f"{sha}  clients/acme.md (file name)", "refs/heads/acme-logo (name)",
                            pushed=self.push("origin", "acme-logo"))

    def test_personal_data_deleted_by_a_later_commit(self) -> None:
        sha = self.commit("notes.md", f"{ADDRESS}\n")
        self.commit("notes.md", "none\n")
        self.assert_stopped(f"{sha}  notes.md:1", f"git rebase -i {sha}^")

    def test_a_conflict_solved_with_personal_data(self) -> None:
        self.git("switch", "-q", "-c", "discount")
        self.commit("cart.py", "total = 1\n")
        self.git("switch", "-q", "main")
        self.commit("cart.py", "total = 2\n")
        self.run_git("merge", "discount")
        (self.root / "cart.py").write_text(f"total = 3\n# ask {ADDRESS}\n")
        self.git("commit", "-q", "-a", "-m", "Merge the discount")
        self.assert_stopped(f"{self.git('rev-parse', 'HEAD')[:8]}  cart.py:2")

    def test_an_annotated_tag(self) -> None:
        self.git("tag", "-a", "v1", "-m", f"Thanks to {ADDRESS}")
        self.assert_stopped("refs/tags/v1 (annotated tag)", pushed=self.push("origin", "v1"))

    def test_commits_the_remote_has_are_left_alone(self) -> None:
        self.commit("team.md", f"{ADDRESS}\n")
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.commit("cart.py", "total = 1\n")
        self.assertIn("in the 1 new commit", self.push()[1])
        self.assertTrue(self.push("origin", "main:refs/heads/copy")[0])

    def test_a_push_to_a_url_without_a_name(self) -> None:
        self.commit("team.md", f"{ADDRESS}\n")
        with mock.patch.object(check_push, "visibility", return_value=True), mock.patch("sys.stderr"):
            folder = os.getcwd()
            os.chdir(self.root)
            self.addCleanup(os.chdir, folder)
            ref = check_push.PushedRef("refs/heads/main", self.git("rev-parse", "main"), "refs/heads/main", NOBODY)
            self.assertEqual(check_push.check("https://git.example/shop", "https://git.example/shop", [ref]), 1)

    def test_a_private_repository_goes_through(self) -> None:
        self.git("config", "remote.origin.kulmine-public", "false")
        self.commit("team.md", f"{ADDRESS} {TOKEN}\n")
        went_through, printed = self.push()
        self.assertTrue(went_through, printed)
        self.assertIn("is private, so this push needs no check", printed)

    def test_the_refs_of_kulmine_stay_here(self) -> None:
        sha = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/kulmine/before-rewrite", sha)
        self.git("notes", "--ref=refs/notes/kulmine", "add", "-m", "Session: s1", sha)
        printed = self.assert_stopped("refs/kulmine/before-rewrite", "refs/notes/kulmine", "without --mirror",
                                      pushed=self.push("--mirror", "origin"))
        self.assertNotIn("privacy allow", printed)
        self.assertNotIn("kulmine", self.git("for-each-ref", folder=self.remote))

    def test_a_false_alarm_goes_through_once_the_user_allows_it(self) -> None:
        self.commit("team.md", f"{ADDRESS}\n")
        printed = self.assert_stopped()
        code = printed.partition("[")[2].partition("]")[0]
        exit_code, answer = self.privacy("allow", code)
        self.assertEqual(exit_code, 1, "an agent has no terminal")
        self.assertIn("user", answer)
        self.assertEqual(self.privacy("allow", code, answers="")[0], 0)
        self.assertTrue(self.push()[0])

    def test_the_setting_turns_the_check_off(self) -> None:
        turn(self.root, "push_check", is_on=False)
        self.commit("team.md", f"{ADDRESS}\n")
        self.assertEqual(self.push(), (True, ""))

    def test_a_failure_of_the_check_stops_the_push(self) -> None:
        self.config.joinpath("private-words.txt").mkdir()
        self.commit("cart.py", "total = 1\n")
        went_through, printed = self.push()
        self.assertFalse(went_through)
        self.assertIn("--no-verify", printed)

    def test_a_deleted_branch_needs_no_check(self) -> None:
        self.git("push", "-q", "--no-verify", "origin", "main:refs/heads/old")
        self.assertEqual(self.push("origin", ":old"), (True, ""))

    def test_a_worktree_has_the_check_too(self) -> None:
        self.git("worktree", "add", "-q", "-b", "logo", str(self.base / "logo"))
        self.root = self.base / "logo"
        self.commit("team.md", f"{ADDRESS}\n")
        self.assert_stopped("team.md:1", pushed=self.push("origin", "logo"))


class Installation(Repository):
    def setUp(self) -> None:
        super().setUp()
        self.hook = self.root / ".git" / "hooks" / "pre-push"
        self.seen = self.base / "seen"

    def write_hook(self, script: str, hook: Path | None = None) -> None:
        hook = hook or self.hook
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(script)
        hook.chmod(0o755)

    def assert_both_run(self) -> None:
        """The check runs, and the repository's own hook gets git's arguments and stdin."""
        self.commit("hook.txt", self.hook.read_text() if self.hook.exists() else "another folder\n")
        went_through, printed = self.push()
        self.assertTrue(went_through, printed)
        self.assertIn("no personal data", printed)
        self.assertRegex(self.seen.read_text(), r"\Aorigin refs/heads/main \w{40} refs/heads/main \w{40}\n\Z")

    def test_the_user_hears_of_it_once(self) -> None:
        self.assertIn("checks each push", self.start_session()["systemMessage"])
        script = self.hook.read_text()
        self.assertEqual(self.start_session(), {})
        self.assertEqual(self.hook.read_text(), script)

    def test_the_first_message_asks_for_the_names_only_while_the_list_is_empty(self) -> None:
        self.assertIn("Private names", self.start_session()["systemMessage"])
        self.hook.unlink()
        self.config.mkdir(exist_ok=True)
        self.config.joinpath("private-words.txt").write_text("Acme Corp\n", encoding="utf-8")
        self.assertNotIn("Private names", self.start_session()["systemMessage"])

    def test_a_shell_hook_keeps_working(self) -> None:
        for shebang in ("#!/bin/sh", "#!/usr/bin/env bash", "#!/bin/bash -e", "#!/bin/zsh"):
            if not Path(shebang.split()[0][2:]).exists():
                continue
            with self.subTest(shebang):
                self.write_hook(f'{shebang}\nwhile read -r refs; do echo "$1 $refs"; done > "{self.seen}"\n')
                self.start_session()
                self.assert_both_run()

    def test_a_shell_hook_can_still_stop_the_push(self) -> None:
        self.write_hook("#!/bin/sh\nexit 1\n")
        self.start_session()
        self.commit("cart.py", "total = 1\n")
        self.assertFalse(self.push()[0])

    def test_a_hook_in_another_language_keeps_working(self) -> None:
        self.write_hook(f"#!{sys.executable}\nimport sys\nopen({str(self.seen)!r}, 'w').write("
                        "sys.argv[1] + ' ' + sys.stdin.read())\n")
        self.start_session()
        self.assertEqual(self.start_session(), {})
        self.assert_both_run()

    def test_a_linked_hook_leaves_its_file_alone(self) -> None:
        script = self.root / "tools" / "pre-push"
        self.write_hook(f'#!/bin/sh\nwhile read -r refs; do echo "$1 $refs"; done > "{self.seen}"\n', script)
        written = script.read_text()
        self.hook.symlink_to("../../tools/pre-push")
        self.start_session()
        self.assert_both_run()
        self.assertEqual(script.read_text(), written)

    def test_a_hook_that_was_off_stays_off(self) -> None:
        self.write_hook("#!/bin/sh\nexit 1\n")
        self.hook.chmod(0o644)
        self.start_session()
        self.commit("cart.py", "total = 1\n")
        self.assertTrue(self.push()[0])

    def test_an_ignored_folder_of_hooks_gets_the_check(self) -> None:
        """As husky sets it up: the wrapper finds the real hook by its own name and folder."""
        self.commit(".gitignore", ".husky/_\n")
        self.write_hook('#!/bin/sh\n. "$(dirname "$0")/h"\n', self.root / ".husky" / "_" / "pre-push")
        self.write_hook(f'while read -r refs; do echo "$1 $refs"; done > "{self.seen}"\necho "$(basename "$0")" > '
                        f'"{self.seen}.name"\n', self.root / ".husky" / "_" / "h")
        self.git("config", "core.hooksPath", ".husky/_")
        self.start_session()
        self.assert_both_run()
        self.assertEqual(Path(f"{self.seen}.name").read_text(), "pre-push\n")

    def test_a_tracked_folder_of_hooks_is_left_alone(self) -> None:
        self.write_hook("#!/bin/sh\n", self.root / "githooks" / "pre-push")
        self.git("config", "core.hooksPath", "githooks")
        for _ in range(2):
            self.assertIn("would end in a commit", self.start_session()["systemMessage"], "each session warns")
        self.assertEqual((self.root / "githooks" / "pre-push").read_text(), "#!/bin/sh\n")

    def test_a_missing_folder_of_hooks(self) -> None:
        """The setting can sit in the repository's configuration and in the one of a worktree at the same time."""
        main, side = self.root, self.base / "side"
        self.git("config", "extensions.worktreeConfig", "true")
        self.git("worktree", "add", "-q", "-b", "side", str(side))
        self.git("config", "--local", "core.hooksPath", str(main / "gone"))
        self.git("config", "--worktree", "core.hooksPath", str(main / "gone"), folder=side)
        for folder in (main, side, side):
            self.assertIn("kulmine privacy install", self.start_session(folder)["systemMessage"])
        self.assertFalse((main / "gone").exists())
        self.assertEqual(self.privacy("install"), (0, "kulmine checks each push from this repository.\n"))
        for self.root, branch in ((main, "main"), (side, "side")):
            self.commit("team.md", f"{ADDRESS}\n")
            self.assert_stopped("team.md:1", pushed=self.push("origin", branch))

    def test_a_folder_of_hooks_another_branch_has_stays_set(self) -> None:
        self.git("worktree", "add", "-q", "-b", "side", str(self.base / "side"))
        self.write_hook("#!/bin/sh\n", self.base / "side" / "githooks" / "pre-push")
        self.git("config", "core.hooksPath", "githooks")
        self.assertIn("run `kulmine privacy check` before", self.start_session()["systemMessage"])
        exit_code, answer = self.privacy("install")
        self.assertEqual(exit_code, 1)
        self.assertIn("Another branch has the folder", answer)
        self.assertEqual(self.git("config", "core.hooksPath"), "githooks")

    def test_the_step_for_a_missing_folder_set_outside_the_repository_works(self) -> None:
        user_file, system_file, included_file = (self.base / name for name in ("user config", "system", "included"))
        self.env.update({"GIT_CONFIG_GLOBAL": str(user_file), "GIT_CONFIG_SYSTEM": str(system_file)})
        del self.env["GIT_CONFIG_NOSYSTEM"]
        self.git("config", "include.path", str(included_file))
        for file in (user_file, system_file, included_file):
            with self.subTest(file.name):
                self.git("config", "--file", str(file), "core.hooksPath", str(self.base / "gone"))
                warning = self.start_session()["systemMessage"]
                command = warning.partition("Run `")[2].partition("`")[0]
                self.assertIn(str(file), command)
                self.assertIn(command, self.privacy("install")[1], "the command of the repository gives the same step")
                subprocess.run(command, shell=True, check=True, cwd=self.root, env=self.env)
                self.assertEqual(self.privacy("install")[0], 0)
                self.assertNotIn("without a check", self.start_session().get("systemMessage", ""))
                self.commit("team.md", f"{ADDRESS} {file.name}\n")
                self.assert_stopped("team.md:1")

    def test_a_missing_folder_set_by_the_environment(self) -> None:
        self.env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath",
                         "GIT_CONFIG_VALUE_0": str(self.base / "gone")})
        self.assertIn("GIT_CONFIG_COUNT", self.start_session()["systemMessage"])

    def test_a_folder_of_hooks_kulmine_cannot_write(self) -> None:
        self.hook.parent.mkdir(exist_ok=True)
        self.hook.parent.chmod(0o500)
        self.addCleanup(self.hook.parent.chmod, 0o700)
        self.assertIn("could not write its check", self.start_session()["systemMessage"])

    def test_a_push_without_kulmine_says_it_went_unchecked(self) -> None:
        self.start_session()
        (self.config / "plugin-path").unlink()
        self.commit("team.md", f"{ADDRESS}\n")
        went_through, printed = self.push()
        self.assertTrue(went_through)
        self.assertIn("without its check", printed)

    def test_an_older_block_is_replaced(self) -> None:
        self.start_session()
        script = self.hook.read_text()
        self.hook.write_text(script.replace("|| exit 1", "|| exit 2") + "echo after\n")
        self.start_session()
        self.assertEqual(self.hook.read_text(), script + "echo after\n")
        self.assertTrue(self.hook.stat().st_mode & stat.S_IXUSR)

    def test_nothing_outside_a_repository(self) -> None:
        self.assertEqual(self.start_session(self.home), {})


class Kinds(unittest.TestCase):
    def test_addresses_of_people(self) -> None:
        for line in (ADDRESS, f"mailto:{ADDRESS}", f"<{ADDRESS}>", f"a,{ADDRESS.upper()};", "@".join(("jane", "163.com"))):
            self.assertEqual(kinds(line), [personal_data.EMAIL], line)

    def test_addresses_of_nobody(self) -> None:
        for line in ("ada@example.com", "ada@mail.example.org", "dev@shop.test", PUBLIC_ADDRESS, "noreply@github.com",
                     "git@github.com:ada/shop.git", "ssh://deploy@git.shop.io/x", "logo@2x.png", "package@1.2.3-beta.rc",
                     "kulmine@localhost", "@app.route", "user@host"):
            self.assertEqual(kinds(line), [], line)

    def test_secrets(self) -> None:
        letters = "aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA"
        for secret in ("sk-ant-" + letters, "sk_live_" + letters, "xoxb-" + "1234567890-abc", "AKIA" + "ABCDEFGHIJ234567",
                       "lin_api_" + letters, "AIza" + letters + "abc", PRIVATE_KEY,
                       ".".join(("eyJ" + letters, "eyJ" + letters, letters)),
                       f"postgres://shop:{RANDOM}@" + "db.shop.io/orders", f"DB_PASSWORD={RANDOM}",
                       f'"client_secret": "{RANDOM}"', f"token: '{RANDOM}'",
                       "DATABASE_PASSWORD=" + "hT7#kQ9zLm2pX4vB", 'password: "' + 'hunter2horse9Battery"'):
            self.assertEqual(kinds(secret), [personal_data.SECRET], secret)

    def test_text_that_only_looks_secret(self) -> None:
        for line in ("postgres://user:password@db.shop.io", "https://user:hunter2x@localhost/", "sk-learn-is-a-python-library-name",
                     "token = read_token_from_environment(name)", "API_KEY=your-api-key-goes-here-please", "password: ${PASSWORD}",
                     "password = Form1.PasswordField", "password: str = Field1()",
                     'secret_name = "orders/production/database"', "cache_token_count = usage.cache_read_input_tokens"):
            self.assertEqual(kinds(line), [], line)

    def test_home_folder(self) -> None:
        for line in ("/Users/jane/code", "file:///Users/jane", "~/.claude/projects/-Users-jane-code-shop"):
            self.assertEqual(kinds(line), [personal_data.HOME], line)
        for line in ("/Users/janet/code", "/Users/you/code", "~/code"):
            self.assertEqual(kinds(line), [], line)
        self.assertEqual(kinds(r"C:\\Users\\jane\\code", home=r"C:\Users\jane"), [personal_data.HOME])
        self.assertEqual(kinds("/home/user/shop", home="/home/user"), [], "a cloud session's home is nobody's")

    def test_words(self) -> None:
        words = ("Acme Corp", "acme", "hyp")
        for line in ("acme", "ACME!", "acme_site", "newAcme", "acmeClient", "/acme/"):
            self.assertEqual(kinds(line, words), [personal_data.WORD], line)
        for line in ("acmeist", "hyperlink", "HYPERLINK", "type"):
            self.assertEqual(kinds(line, words), [], line)
        matches = personal_data.PersonalData(words, Path("/Users/jane")).found_in("AcmeCorp and acme-corp")
        self.assertEqual({match.text for match in matches}, {"Acme Corp"})

    def test_the_check_finds_a_name_however_the_user_lists_it(self) -> None:
        for typed_line in ("Acme Corp", "- Acme Corp", "* Acme Corp", "• Acme Corp", "1. Acme Corp", "2) Acme Corp", '"Acme Corp",',
                           "#Acme Corp", "  Acme Corp.", "Acme Corp!"):
            self.assertEqual(personal_data.typed_name(typed_line), "Acme Corp", typed_line)
        for client in ("Rossi S.r.l.", "Bianchi & Figli", "AT&T", "O'Brien", "J. Roe", "acme-site", "3M Italia", "Caffè Roma"):
            words = (personal_data.typed_name(unicodedata.normalize("NFD", client)),)
            self.assertEqual(kinds(f"Lamps for {client}, ready", words), [personal_data.WORD], client)

    def test_a_line_with_two_names_is_refused(self) -> None:
        for typed_line in ("Acme, Roe", "Acme; Roe", "Acme / Roe", "Acme | Roe", "Acme - Roe", "Acme – Roe", "Acme + Roe", "Acme\tRoe",
                           "Acme: Roe", "Acme (Roe)", "- [ ] Acme", "ab", "* ab", "a b", "a--", "----", "___", "- - -", "&&&", "!!", "#", ""):
            with self.subTest(typed_line), self.assertRaises(personal_data.UnfindableName):
                personal_data.typed_name(typed_line)

    def test_an_added_line_that_looks_like_a_header(self) -> None:
        patch_lines = ["\0" + "a" * 40, "diff --git a/x b/x", "--- a/x", "+++ b/x", "@@ -1 +1,2 @@", "--- b", "+++ b/fake", "+second",
                       "@@ -9,0 +11 @@", "+third"]
        self.assertEqual([(place.where, text) for place, text in check_push.added_lines_in(patch_lines)],
                         [("x:1", "++ b/fake"), ("x:2", "second"), ("x:11", "third")])


class Remotes(unittest.TestCase):
    def test_the_web_address_of_a_remote(self) -> None:
        with mock.patch.object(check_push, "ssh_host", {"github-work": "github.com"}.get):
            self.assertEqual(check_push.web_address("git@github-work:ada/shop.git"), "https://github.com/ada/shop.git")
            self.assertEqual(check_push.web_address("ssh://git@github-work:22/ada/shop"), "https://github.com/ada/shop")
        self.assertEqual(check_push.web_address("https://ada:secret@git.example/shop"), "https://git.example/shop")
        for folder in ("/srv/shop.git", "../shop", "file:///srv/shop.git", r"C:\code\shop"):
            self.assertIsNone(check_push.web_address(folder), folder)

    def test_the_answers_of_a_host(self) -> None:
        for exit_code, error, answer in ((0, "", True), (128, "fatal: could not read Username for 'https://git.example'", False),
                                         (128, "fatal: repository 'https://git.example/shop/' not found", False),
                                         (128, "fatal: unable to access 'x': CONNECT tunnel failed, response 403", None),
                                         (128, "fatal: Could not resolve host: git.example", None)):
            with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], exit_code, "", error)):
                self.assertIs(check_push.is_public("https://git.example/shop"), answer, error)

    def test_a_silent_host_counts_as_public(self) -> None:
        with mock.patch.object(check_push, "is_public", return_value=None), \
                mock.patch.object(check_push, "git_setting", return_value=[]):
            self.assertIsNone(check_push.visibility("origin", "https://git.example/shop"))


class Words(Repository):
    def open_in_claude(self, *folders: Path) -> None:
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(folder): {} for folder in folders}}))

    def test_the_list_from_the_terminal(self) -> None:
        self.assertEqual(self.privacy("words", "add", "Acme Corp", "acme corp", "Roe")[0], 0)
        self.privacy("words", "add", "roe", "Bluebird")
        self.privacy("words", "remove", "ROE")
        printed = self.privacy("words")[1]
        self.assertEqual(printed.splitlines()[:-1], ["Acme Corp", "Bluebird"])
        for refused_word in ("ab", "Acme Corp, Roe"):
            self.assertEqual(self.privacy("words", "add", refused_word)[0], 1, refused_word)
        self.assertEqual(self.privacy("words")[1], printed)

    def test_a_line_without_a_name_stops_no_push(self) -> None:
        self.config.mkdir(exist_ok=True)
        self.config.joinpath("private-words.txt").write_text("Acme\n----\n___\na--\n", encoding="utf-8")
        self.commit("cart.py", "total = 1\n", "Add a total")
        self.assertEqual(self.privacy("check"), (0, "No personal data in 1 commit.\n"))
        self.assertEqual(self.privacy("words")[1].splitlines()[:-1], ["Acme"])
        self.commit("team.md", "Lamps for ACME\n")
        self.assertEqual(self.privacy("check")[0], 1)

    def test_a_name_removed_from_the_list_comes_without_a_tick(self) -> None:
        # macOS may give a folder's name with its accents apart.
        names = ["zorbaco", unicodedata.normalize("NFD", "caffèquux")]
        for name in names:
            self.git("init", "-q", str(self.base / name), folder=self.base)
        self.open_in_claude(*(self.base / name for name in names))
        self.env["PATH"] = f"{self.base / 'bin'}{os.pathsep}{self.env['PATH']}"
        self.privacy("words", "suggest", answers="\n")
        self.assertEqual(self.privacy("words")[1].splitlines()[:-1], ["caffèquux", "zorbaco"])
        self.privacy("words", "remove", *names)
        for _ in range(2):
            printed = self.privacy("words", "suggest", answers="\n")[1]
            self.assertRegex(printed, r"\[ \] +1\. caffèquux  \(private project\. You left it out\.\)\s+\[ \] +2\. zorbaco")
            self.assertEqual(self.privacy("words")[1].splitlines()[:-1], [])
        self.privacy("words", "add", "zorbaco")
        self.assertRegex(self.privacy("words", "suggest", answers="\n")[1], r"\[ \] +1\. caffèquux[^\n]+\n[^\n]+Enter")

    def test_suggestions_from_this_computer(self) -> None:
        project = self.base / "zorbaco"
        self.git("init", "-q", str(project), folder=self.base)
        client = project / "clients" / "quuxly"
        client.mkdir(parents=True)
        (project / "docs").mkdir()
        self.open_in_claude(project, client, project / "docs", self.base / "gone")
        self.git("config", "user.email", ADDRESS)
        self.env["PATH"] = f"{self.base / 'bin'}{os.pathsep}{self.env['PATH']}"
        gh = self.base / "bin" / "gh"
        gh.parent.mkdir()
        gh.write_text("#!/bin/sh\necho '[{\"name\": \"flimzy\"}]'\n")
        gh.chmod(0o755)
        self.assertEqual(self.privacy("words", "suggest")[0], 1, "an agent has no terminal")
        exit_code, printed = self.privacy("words", "suggest", answers="\n")
        self.assertEqual(exit_code, 0, printed)
        self.assertRegex(printed, r"\[ \] +\d+\. docs  \(folder of zorbaco\. A common or short word: it would stop many pushes\.\)")
        self.assertEqual(self.privacy("words")[1].splitlines()[:-1], ["flimzy", "jane.roe", "quuxly", "zorbaco"])

    def test_the_user_switches_names_and_can_leave(self) -> None:
        proposed = [privacy.Suggestion("acme", "", False), privacy.Suggestion("notes", "", True)]
        for answers, words in ((["1 2", ""], ["notes"]), ([""], ["acme"]), (["q"], None), (EOFError, None)):
            with mock.patch("builtins.input", side_effect=answers), mock.patch("builtins.print"):
                self.assertEqual(privacy.pick(proposed), words)

    def test_the_check_of_commits_without_a_push(self) -> None:
        self.assertEqual(self.privacy("check"), (0, "No personal data in 0 commits.\n"))
        sha = self.commit("team.md", f"{ADDRESS}\n")
        exit_code, printed = self.privacy("check")
        self.assertEqual(exit_code, 1)
        self.assertIn(f"{sha}  team.md:1", printed)
        self.assertEqual(self.privacy("check", "main~1")[0], 0)


if __name__ == "__main__":
    unittest.main()
