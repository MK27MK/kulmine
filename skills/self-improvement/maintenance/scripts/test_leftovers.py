"""leftovers.py: what it deletes, what it keeps and what it changes without the flag, on throwaway repositories with a
bare remote. Run with `python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import leftovers

LONG_AGO = int(time.time()) - 30 * leftovers.DAY
YESTERDAY = int(time.time()) - leftovers.DAY


def day(moment: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(moment))


QUESTION_DAY = day(LONG_AGO + 10 * leftovers.DAY)
CATALOG = [f"product {number}" for number in range(1, 21)]


class Shop:
    """A shop's repository and its bare remote. Everything in it is a month old unless a test says otherwise."""

    def __init__(self, folder: Path) -> None:
        self.root, self.remote, self.programs = folder / "shop", folder / "shop.git", folder / "programs"
        self.sessions = folder / "claude/projects"
        self.programs.mkdir()
        self.program("lsof", "exit 1")
        config = folder / "gitconfig"
        config.write_text("[user]\n name = Ada\n email = ada@example.com\n"
                          "[init]\n defaultBranch = main\n templateDir =\n[advice]\n detachedHead = false\n")
        self.environment = {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_SYSTEM": os.devnull,
                            "CLAUDE_CONFIG_DIR": str(folder / "claude"),
                            "PATH": f"{self.programs}{os.pathsep}{os.environ['PATH']}"}
        self.root.mkdir()
        self.git("init", "--quiet", "--bare", str(self.remote))
        self.git("init", "--quiet")
        self.git("remote", "add", "origin", str(self.remote))
        self.write("catalog.txt", "\n".join(CATALOG) + "\n")
        self.write(".gitignore", "*.local\nnode_modules/\n")
        self.commit("Open the shop")
        self.git("push", "--quiet", "--set-upstream", "origin", "main")

    def program(self, name: str, script: str) -> None:
        """A program that stands in for the real one on the PATH."""
        path = self.programs / name
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)

    def git(self, *arguments: str, folder: Path | None = None, moment: int = LONG_AGO) -> str:
        dates = {"GIT_AUTHOR_DATE": f"@{moment} +0000", "GIT_COMMITTER_DATE": f"@{moment} +0000"}
        return subprocess.run(["git", *arguments], cwd=folder or self.root, capture_output=True, text=True, check=True,
                              env={**os.environ, **self.environment, **dates}).stdout.strip()

    def write(self, name: str, text: str, folder: Path | None = None) -> Path:
        path = (folder or self.root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit(self, message: str, folder: Path | None = None, moment: int = LONG_AGO) -> None:
        self.git("add", "--all", folder=folder, moment=moment)
        self.git("commit", "--quiet", "--message", message, folder=folder, moment=moment)

    def reprice(self, number: int, price: str, folder: Path | None = None) -> None:
        """A commit that changes one line of the catalog."""
        lines = ((folder or self.root) / "catalog.txt").read_text().splitlines()
        lines[number - 1] = f"product {number}: {price}"
        self.write("catalog.txt", "\n".join(lines) + "\n", folder)
        self.git("commit", "--quiet", "--all", "--message", f"Price product {number} at {price}", folder=folder)

    def branch(self, name: str, *numbers: int, is_pushed: bool = True) -> None:
        """A branch off main with a commit for each product it prices; main is checked out again at the end."""
        self.git("switch", "--quiet", "--create", name, "main")
        for number in numbers:
            self.reprice(number, f"{number} euro")
        if is_pushed:
            self.git("push", "--quiet", "--set-upstream", "origin", name)
        self.git("switch", "--quiet", "main")

    def push(self) -> None:
        self.git("push", "--quiet", "origin", "main")

    def merge(self, *names: str) -> None:
        for name in names:
            self.git("merge", "--quiet", "--no-ff", "--message", f"Merge {name}", name)
        self.push()

    def finished(self, *names: str) -> None:
        """Branches pushed and merged, each with a change far enough from the others to merge."""
        for number, name in enumerate(names):
            self.branch(name, 4 * number + 1)
        self.merge(*names)

    def worktree(self, name: str, *arguments: str) -> Path:
        """A worktree beside the shop; without arguments, on a branch of its own name that adds no commit to main."""
        folder = self.root.parent / f"shop-{name}"
        *options, start = arguments or ("-b", name, "main")
        self.git("worktree", "add", "--quiet", *options, str(folder), start)
        self.age(folder)
        return folder

    def age(self, *folders: Path) -> None:
        """Every file a month old, in worktrees made two days before."""
        for folder in folders:
            git_folder = Path((folder / ".git").read_text().strip().replace("gitdir: ", ""))
            os.utime(git_folder / "commondir", (LONG_AGO - 2 * leftovers.DAY,) * 2)
            for path in (folder, *folder.rglob("*")):
                os.utime(path, (LONG_AGO, LONG_AGO), follow_symlinks=False)

    def run(self, *flags: str, **variables: str) -> str:
        printed = io.StringIO()
        with mock.patch.dict(os.environ, {**self.environment, **variables}), contextlib.redirect_stdout(printed):
            if "CLAUDE_PID" not in variables:
                os.environ.pop("CLAUDE_PID", None)
            self.exit_code = leftovers.main([*flags, "--root", str(self.root)])
        return printed.getvalue()

    def delete_all(self, **variables: str) -> str:
        """Name every branch and worktree there is: work in danger must stay even then."""
        worktrees = re.findall(r"^worktree (.*)$", self.git("worktree", "list", "--porcelain"), re.M)
        branches = self.git("for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads", "refs/remotes").splitlines()
        return self.run("--delete", *worktrees, *branches, **variables)

    def paste(self, command: str, moment: int = LONG_AGO) -> None:
        """Run a printed command as the user would, whatever its exit code: two undos can create the same branch."""
        dates = {"GIT_AUTHOR_DATE": f"@{moment} +0000", "GIT_COMMITTER_DATE": f"@{moment} +0000"}
        subprocess.run(command, shell=True, cwd=self.root, env={**os.environ, **self.environment, **dates},
                       capture_output=True)

    def branches(self, folder: Path | None = None) -> set[str]:
        return set(self.git("for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads", folder=folder).splitlines())

    def remote_branches(self) -> set[str]:
        return self.branches(self.remote)


class ShopTest(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shop = Shop(Path(os.path.realpath(folder.name)))

    def verdict(self, printed: str, name: str | Path) -> str:
        """What the script says of a branch or a worktree."""
        found = re.search(rf"^- [a-z ]+ {re.escape(str(name))} at \w+: (.*)$", printed, re.M)
        self.assertIsNotNone(found, f"nothing about {name} in:\n{printed}")
        return found[1]


class FinishedBranchTest(ShopTest):
    def test_a_merged_a_squashed_and_a_rebased_branch_go_here_and_on_the_remote(self):
        for name, numbers in {"merged": (1,), "squashed": (3, 5), "rebased": (7, 9)}.items():
            self.shop.branch(name, *numbers)
        self.shop.reprice(20, "sold out")
        self.shop.git("merge", "--quiet", "--squash", "squashed")
        self.shop.commit("Price products 3 and 5")
        squash = self.shop.git("rev-parse", "HEAD")[:7]
        self.shop.git("cherry-pick", "main..rebased")
        last_pick = self.shop.git("rev-parse", "HEAD")[:7]
        self.shop.reprice(5, "sold out")  # a later change to a squashed line
        self.shop.merge("merged")
        merge = self.shop.git("rev-parse", "HEAD")[:7]
        self.shop.reprice(20, "5 euro")
        self.shop.push()
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main"})
        self.assertEqual(self.shop.remote_branches(), {"main"})
        for name, commit in (("merged", merge), ("origin/squashed", squash), ("rebased", last_pick)):
            self.assertEqual(self.verdict(printed, name), f"merged into origin/main with {commit}")

    def test_the_printed_commands_bring_everything_back_even_after_a_garbage_collection(self):
        self.shop.finished("cart", "search")
        self.shop.git("branch", "--delete", "--force", "search")
        self.shop.branch("badge", 13)  # deleted first: at the end only the reflog of the deletions leads to it
        self.shop.git("merge", "--quiet", "--squash", "badge")
        self.shop.commit("Price product 13")
        self.shop.push()
        folder = self.shop.root.parent / "the cart"
        self.shop.git("worktree", "add", "--quiet", str(folder), "cart")
        self.shop.age(folder)

        def state() -> list[str]:
            return [self.shop.git("worktree", "list", "--porcelain"), self.shop.git("for-each-ref", "refs/heads"),
                    self.shop.git("for-each-ref", folder=self.shop.remote)]

        before = state()
        printed = self.shop.delete_all()
        self.assertFalse(folder.exists())
        self.assertNotEqual(state(), before)
        self.shop.git("reflog", "expire", "--expire=now", "HEAD")  # HEAD was on each branch weeks ago
        self.shop.git("gc", "--quiet", "--prune=now")
        for command in re.findall(r"^  undo: (.*)$", printed, re.M):
            self.shop.paste(command)
        self.assertEqual(state(), before)

    def test_the_undo_of_a_worktree_keeps_the_commits_its_branch_got_since(self):
        self.shop.finished("cart")
        folder = self.shop.worktree("cart", "cart")
        [undo] = re.findall(r"^  undo: (.*)$", self.shop.run("--delete", str(folder)), re.M)
        self.shop.git("switch", "--quiet", "cart")
        self.shop.reprice(9, "9 euro")
        newest = self.shop.git("rev-parse", "cart")
        self.shop.git("switch", "--quiet", "main")
        self.shop.paste(undo)
        self.assertEqual(self.shop.git("rev-parse", "HEAD", folder=folder), newest)
        self.assertEqual(self.shop.git("branch", "--show-current", folder=folder), "cart")

    def test_an_undo_reaches_the_shell_as_one_command_whatever_the_name(self):
        name = "feat(cart);touch${IFS}injected"
        self.shop.branch(name, 1)
        self.shop.merge(name)
        self.shop.git("branch", "--delete", "--force", name)
        self.shop.git("update-ref", "-d", f"refs/heads/{name}", folder=self.shop.remote)
        [undo] = re.findall(r"^  undo: (.*)$", self.shop.run("--delete", f"origin/{name}"), re.M)
        self.shop.paste(undo)
        self.assertIn(f"origin/{name}", self.shop.git("for-each-ref", "--format=%(refname:lstrip=2)", "refs/remotes"))
        self.assertFalse((self.shop.root / "injected").exists())

    def test_a_branch_never_committed_to_is_not_called_merged(self):
        self.shop.branch("idea")
        self.shop.reprice(1, "sold out")
        self.shop.push()
        self.assertEqual(self.verdict(self.shop.delete_all(), "idea"), "it adds no commit to origin/main")
        self.assertEqual(self.shop.branches(), {"main"})
        self.assertEqual(self.shop.remote_branches(), {"main"})

    def test_a_squashed_branch_goes_whatever_its_files_are_called(self):
        self.shop.git("switch", "--quiet", "--create", "notes")
        self.shop.write(":notes.txt", "call the supplier\n")
        self.shop.commit("Call the supplier")
        self.shop.git("switch", "--quiet", "main")
        self.shop.git("merge", "--quiet", "--squash", "notes")
        self.shop.commit("Add the notes")
        self.shop.push()
        self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main"})

    def test_without_a_remote_the_local_default_branch_decides(self):
        self.shop.branch("done", 1, is_pushed=False)
        self.shop.branch("open", 2, is_pushed=False)
        self.shop.merge("done")
        self.shop.git("remote", "remove", "origin")
        self.assertIn("merged into main with", self.verdict(self.shop.delete_all(), "done"))
        self.assertEqual(self.shop.branches(), {"main", "open"})


class UnfinishedBranchTest(ShopTest):
    def test_a_branch_with_any_change_missing_from_the_remote_stays(self):
        self.shop.branch("half", 1, 3)
        self.shop.branch("unpushed", 5, is_pushed=False)
        self.shop.branch("only-local", 7)
        self.shop.git("switch", "--quiet", "--create", "cancelled")
        self.shop.reprice(9, "9 euro")
        self.shop.git("revert", "--no-edit", "HEAD")
        self.shop.git("switch", "--quiet", "main")
        self.shop.reprice(20, "sold out")
        self.shop.git("cherry-pick", "half~1")
        self.shop.push()
        self.shop.git("merge", "--quiet", "--no-ff", "--message", "Merge only-local", "only-local")
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "half", "unpushed", "only-local", "cancelled"})
        self.assertEqual(self.shop.remote_branches(), {"main", "half", "only-local"})
        self.assertEqual(self.verdict(printed, "half"),
                         "2 commits are missing from origin/main, last moved 30 days ago")
        self.assertIn("1 commit is missing from origin/main, merged only into the local main",
                      self.verdict(printed, "only-local"))

    def test_a_branch_with_a_history_of_its_own_stays_and_stops_nothing(self):
        self.shop.finished("cart")
        self.shop.git("switch", "--quiet", "--orphan", "website")
        self.shop.write("index.html", "<h1>The shop</h1>\n")
        self.shop.commit("Open the website")
        self.shop.git("switch", "--quiet", "main")
        self.assertIn("1 commit is missing from origin/main", self.verdict(self.shop.delete_all(), "website"))
        self.assertEqual(self.shop.branches(), {"main", "website"})

    def test_a_branch_the_default_one_reverted_stays(self):
        self.shop.finished("replaced", "restored", "merged")
        self.shop.git("revert", "--no-edit", "--mainline", "1", "HEAD")
        self.shop.git("revert", "--no-edit", "--mainline", "1", "HEAD~2")
        self.shop.git("revert", "--no-edit", "HEAD")  # the branch `restored` is back
        self.shop.branch("squashed", 13)
        self.shop.git("merge", "--quiet", "--squash", "squashed")
        self.shop.commit("Price product 13")
        self.shop.git("revert", "--no-edit", "HEAD")
        self.shop.branch("forwarded", 17)
        self.shop.git("merge", "--quiet", "--ff-only", "forwarded")
        self.shop.git("revert", "--no-edit", "HEAD")
        self.shop.reprice(1, "sold out")  # a later change to the line of the branch `replaced`
        self.shop.git("commit", "--quiet", "--allow-empty", "--message", "Deploy again")
        self.shop.push()
        self.shop.branch("idea")  # starts from a commit that changes nothing
        self.shop.reprice(20, "sold out")
        self.shop.push()
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "merged", "squashed", "forwarded"})
        self.assertEqual(self.shop.remote_branches(), {"main", "merged", "squashed", "forwarded"})
        for name in ("merged", "origin/squashed", "forwarded"):
            self.assertRegex(self.verdict(printed, name), r"merged into origin/main with \w{7} and undone there since")

    def test_the_remote_says_which_branch_is_the_default(self):
        self.shop.git("push", "--quiet", "origin", "main:storefront")
        self.shop.git("symbolic-ref", "HEAD", "refs/heads/storefront", folder=self.shop.remote)
        self.shop.finished("cart")
        self.assertIn("missing from origin/storefront", self.verdict(self.shop.delete_all(), "cart"))
        self.assertEqual(self.shop.branches(), {"main", "cart"})

    def test_a_merge_driver_that_hides_a_change_proves_nothing(self):
        self.shop.write(".gitattributes", "lock.txt merge=ours\nchanges.txt merge=union\n")
        for name in ("lock.txt", "changes.txt"):
            self.shop.write(name, "one\ntwo\nthree\n")
        self.shop.git("config", "merge.ours.driver", "true")
        self.shop.commit("Add a lock file and the changes")
        for branch, name, text in (("locks", "lock.txt", "one\n2\nthree\n"), ("drops", "changes.txt", "one\nthree\n")):
            self.shop.git("switch", "--quiet", "--create", branch, "main")
            self.shop.write(name, text)
            self.shop.commit(f"Change {name}")
            self.shop.git("switch", "--quiet", "main")
        for name in ("lock.txt", "changes.txt"):
            self.shop.write(name, "one\nTWO\nthree\n")
        self.shop.commit("Change the same lines")
        self.shop.push()
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "locks", "drops"})
        for name in ("locks", "drops"):
            self.assertIn("1 commit is missing from origin/main", self.verdict(printed, name))


class KeptBranchTest(ShopTest):
    def use_github(self, answer: str, parent: dict | None = None, answer_about_parent: str = "exit 1") -> None:
        """The same remote behind a GitHub address, with a `gh` that answers about its pull requests and its parent."""
        address = "https://github.com/ada/shop.git"
        self.shop.git("remote", "set-url", "origin", address)
        self.shop.git("config", f"url.{self.shop.remote}.insteadOf", address)
        repository = json.dumps({"url": address.removesuffix(".git"), "parent": parent})
        self.shop.program("gh", f"""case "$*" in
            "repo view"*) echo '{repository}' ;;
            *"--repo github.com/acme/shop"*) {answer_about_parent} ;;
            *) {answer} ;;
        esac""")

    def test_the_branch_in_use_and_the_long_lived_ones_stay(self):
        self.shop.finished("current", "staging", "release/2")
        self.shop.git("switch", "--quiet", "current")
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "current", "staging", "release/2"})
        self.assertEqual(self.shop.remote_branches(), {"main", "current", "staging", "release/2"})
        self.assertIn(f"it is checked out in {self.shop.root}", self.verdict(printed, "current"))
        self.assertIn("a local branch that follows it stays", self.verdict(printed, "origin/current"))

    def test_both_branches_of_an_open_pull_request_stay(self):
        self.shop.finished("cart", "checkout", "search")
        self.shop.git("branch", "basket", "cart")
        self.shop.git("branch", "--quiet", "--set-upstream-to", "origin/cart", "basket")
        self.shop.git("branch", "--quiet", "--set-upstream-to", "origin/main", "search")
        self.use_github("""echo '[{"headRefName": "cart", "baseRefName": "checkout"},
                                  {"headRefName": "fix", "baseRefName": "main"}]'""")
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "cart", "basket", "checkout"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart", "checkout"})
        self.assertIn("it has an open pull request", self.verdict(printed, "basket"))

    def test_a_branch_of_a_fork_with_a_pull_request_on_the_parent_stays(self):
        self.shop.finished("cart", "search")
        parent = {"name": "shop", "owner": {"login": "acme"}}
        self.use_github("echo '[]'", parent)
        self.assertIn("it may have an open pull request", self.verdict(self.shop.delete_all(), "search"))
        self.use_github("echo '[]'", parent, """echo '[{"headRefName": "cart", "baseRefName": "main"}]'""")
        self.assertIn("it has an open pull request", self.verdict(self.shop.delete_all(), "origin/cart"))
        self.assertEqual(self.shop.branches(), {"main", "cart"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart"})

    def test_when_nobody_can_tell_the_open_pull_requests_the_published_branches_stay(self):
        self.shop.finished("cart", "gone", "draft")
        self.shop.git("branch", "--quiet", "--set-upstream-to", "origin/main", "draft")
        for name in ("gone", "draft"):
            self.shop.git("update-ref", "-d", f"refs/heads/{name}", folder=self.shop.remote)
        self.use_github("exit 4")
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "cart"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart"})
        self.assertIn("it may have an open pull request", self.verdict(printed, "cart"))
        (self.shop.programs / "gh").unlink()
        # A link would hide from git the folder with its other programs.
        self.shop.program("git", f'exec "{shutil.which("git")}" "$@"')
        printed = self.shop.delete_all(PATH=str(self.shop.programs))
        self.assertIn("it may have an open pull request", self.verdict(printed, "cart"))

    def test_a_branch_with_a_stash_stays(self):
        self.shop.finished("cart", "search")
        self.shop.git("switch", "--quiet", "cart")
        self.shop.write("catalog.txt", "half an idea\n")
        self.shop.git("stash", "push", "--quiet", "--message", "an idea")
        self.shop.git("switch", "--quiet", "main")
        self.assertIn("a stash was made on it", self.verdict(self.shop.delete_all(), "cart"))
        self.assertEqual(self.shop.branches(), {"main", "cart"})

    def test_a_branch_moved_or_committed_to_in_the_last_days_stays(self):
        self.shop.git("branch", "just-made", moment=YESTERDAY)
        self.shop.git("switch", "--quiet", "--create", "fresh")
        self.shop.write("fresh.txt", "fresh")
        self.shop.commit("Add a fresh page", moment=YESTERDAY)
        self.shop.git("push", "--quiet", "origin", "fresh")
        self.shop.git("switch", "--quiet", "main")
        self.shop.merge("fresh")
        self.shop.git("branch", "--delete", "--force", "fresh")
        printed = self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main", "just-made"})
        self.assertEqual(self.shop.remote_branches(), {"main", "fresh"})
        self.assertIn("it moved 1 day ago", self.verdict(printed, "origin/fresh"))

    def test_a_branch_that_moves_after_its_verdict_stays(self):
        self.shop.finished("cart", "search")
        self.shop.git("branch", "--delete", "--force", "search")
        delete = leftovers.Repository.delete

        def move_and_delete(repository: leftovers.Repository, leftover: leftovers.Leftover) -> None:
            self.shop.git("update-ref", "refs/heads/cart", "main")
            self.shop.git("update-ref", "refs/heads/search", "main", folder=self.shop.remote)
            delete(repository, leftover)

        with mock.patch.object(leftovers.Repository, "delete", move_and_delete):
            printed = self.shop.delete_all()
        self.assertIn("deleting it failed: it has just moved", self.verdict(printed, "cart"))
        self.assertIn("deleting it failed", self.verdict(printed, "origin/search"))
        self.assertEqual(self.shop.branches(), {"main", "cart"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart", "search"})


class NamedTest(ShopTest):
    def test_only_the_named_ones_go(self):
        self.shop.finished("cart", "showroom", "v2")  # merged alike: nothing here tells that showroom deploys
        search = self.shop.worktree("search")
        self.assertIn("- remote branch origin/showroom at", self.shop.run().split("Stay:")[0])
        printed = self.shop.run("--delete", "cart", "origin/cart")
        self.assertEqual(self.shop.branches(), {"main", "showroom", "v2", "search"})
        self.assertEqual(self.shop.remote_branches(), {"main", "showroom", "v2"})
        self.assertTrue(search.exists())
        self.assertNotIn("showroom", printed)

    def test_what_an_unnamed_one_needs_stays(self):
        self.shop.finished("cart")
        search = self.shop.worktree("search")
        printed = self.shop.run("--delete", "origin/cart", "search")
        self.assertIn("a local branch that follows it stays", self.verdict(printed, "origin/cart"))
        self.assertIn(f"it is checked out in {search}", self.verdict(printed, "search"))
        self.assertEqual(self.shop.branches(), {"main", "cart", "search"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart"})

    def test_without_a_name_nothing_can_be_deleted(self):
        for flags in (["--delete"], ["--unmerged", QUESTION_DAY], ["--delete", "main", "--unmerged"]):
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.shop.run(*flags)

    def test_a_name_outside_the_list_is_reported(self):
        self.shop.finished("cart")
        printed = self.shop.run("--delete", "cart", "crat", "origin/crat")
        self.assertTrue(printed.endswith("Not in the list:\n- crat\n- origin/crat\n"), printed)
        self.assertEqual(self.shop.exit_code, 1)
        self.assertEqual(self.shop.branches(), {"main"})


class BroughtBackTest(ShopTest):
    def test_what_somebody_brings_back_after_its_deletion_goes_only_at_a_new_word_of_the_user(self):
        self.shop.finished("cart")
        self.shop.branch("wishlist", 9)
        self.shop.branch("gift-note", 13)
        self.shop.git("branch", "--delete", "--force", "gift-note")
        self.shop.git("update-ref", "-d", "refs/heads/gift-note", folder=self.shop.remote)
        folder = self.shop.worktree("old", "--detach", "main~1")
        names = [str(folder), "cart", "origin/cart", "wishlist", "origin/wishlist", "origin/gift-note"]
        first_answer = ("--delete", *names, "--unmerged", QUESTION_DAY)
        undos = re.findall(r"^  undo: (.*)$", self.shop.run(*first_answer), re.M)
        self.assertEqual(len(undos), len(names))
        now = time.time()
        for undo in undos:
            self.shop.paste(undo, moment=int(now) + 1)
        with mock.patch.object(leftovers.time, "time", return_value=now + 8 * leftovers.DAY):
            for printed in (self.shop.run(), self.shop.run(*first_answer)):
                for name in names:
                    self.assertIn("it came back after its deletion 8 days ago", self.verdict(printed, name))
            self.assertIn("1 commit is missing from origin/main, last moved", self.verdict(printed, "wishlist"))
            self.assertEqual(self.shop.branches(), {"main", "cart", "wishlist"})
            self.assertEqual(self.shop.remote_branches(), {"main", "cart", "wishlist"})
            self.assertTrue(folder.exists())
            self.shop.run("--delete", *names, "--unmerged", day(now + 2 * leftovers.DAY))
        self.assertEqual(self.shop.branches(), {"main"})
        self.assertEqual(self.shop.remote_branches(), {"main"})
        self.assertFalse(folder.exists())

    def test_a_branch_whose_deletion_failed_goes_at_the_next_try(self):
        self.shop.finished("cart")
        hook = self.shop.write(".git/hooks/reference-transaction", "#!/bin/sh\ngrep -q 0000000.*refs/heads/cart || exit 0\n"
                                                                   "test \"$1\" != prepared\n")
        hook.chmod(0o755)
        self.assertIn("deleting it failed", self.verdict(self.shop.run("--delete", "cart"), "cart"))
        hook.unlink()
        self.shop.run("--delete", "cart")
        self.assertEqual(self.shop.branches(), {"main"})


class GivenUpTest(ShopTest):
    """The user's word deletes a branch whose work the default branch lacks."""

    def test_a_branch_goes_with_its_worktree_and_the_undo_brings_its_commits_back(self):
        self.shop.branch("gift-note", 1, 5)
        self.shop.branch("wishlist", 9)
        commit = self.shop.git("rev-parse", "gift-note")
        folder = self.shop.worktree("gift-note", "gift-note")
        names = ("--delete", str(folder), "gift-note", "origin/gift-note")
        self.assertIn("2 commits are missing from origin/main", self.verdict(self.shop.run(*names), "gift-note"))
        self.assertTrue(folder.exists())
        printed = self.shop.run(*names, "--unmerged", QUESTION_DAY)
        self.assertEqual(self.verdict(printed, "gift-note"), "2 commits are missing from origin/main")
        self.assertFalse(folder.exists())
        self.assertEqual(self.shop.branches(), {"main", "wishlist"})
        self.assertEqual(self.shop.remote_branches(), {"main", "wishlist"})
        self.shop.git("reflog", "expire", "--expire=now", "HEAD")
        self.shop.git("gc", "--quiet", "--prune=now")
        self.shop.git("branch", "gift-note", commit)
        self.assertIn(f"undo: git branch gift-note {commit}", printed)

    def test_every_other_check_holds(self):
        for number, name in enumerate(("cart", "gh-pages", "search"), start=1):
            self.shop.branch(name, number, is_pushed=False)
        self.shop.write("notes.txt", "an idea", self.shop.worktree("cart", "cart"))
        self.shop.git("switch", "--quiet", "search")
        self.shop.write("banner.txt", "a banner")
        self.shop.git("stash", "push", "--quiet", "--include-untracked")
        self.shop.git("switch", "--quiet", "main")
        cart = self.shop.root.parent / "shop-cart"
        printed = self.shop.run("--delete", str(cart), "cart", "gh-pages", "search", "--unmerged", QUESTION_DAY)
        for name, reason in {cart: "uncommitted changes or untracked files", "cart": f"it is checked out in {cart}",
                             "gh-pages": "its name marks a branch the project keeps",
                             "search": "a stash was made on it"}.items():
            self.assertIn(reason, self.verdict(printed, name))
        self.assertEqual(self.shop.branches(), {"main", "cart", "gh-pages", "search"})

    def test_the_word_of_the_user_counts_for_the_work_they_judged(self):
        after_the_question = LONG_AGO + 15 * leftovers.DAY
        self.shop.branch("cart", 1)
        self.shop.branch("search", 5, is_pushed=False)
        self.shop.branch("gift-note", 13, is_pushed=False)
        search, sketch = self.shop.worktree("search", "search"), self.shop.worktree("sketch", "--detach", "gift-note")
        colleague = self.shop.root.parent / "colleague"
        self.shop.git("clone", "--quiet", str(self.shop.remote), str(colleague))
        self.shop.git("switch", "--quiet", "cart", folder=colleague)
        self.shop.reprice(9, "9 euro", colleague)
        self.shop.git("push", "--quiet", "origin", "cart", folder=colleague)
        self.shop.git("fetch", "--quiet", moment=after_the_question)
        ran = self.shop.write("node_modules/till.js", "ran after the question", sketch)
        self.shop.age(sketch)
        os.utime(ran, (after_the_question,) * 2)
        names = ("cart", "origin/cart", str(search), "search", str(sketch))
        printed = self.shop.run("--delete", *names, "--unmerged", QUESTION_DAY)
        self.assertEqual(self.verdict(printed, "origin/cart"),
                         "2 commits are missing from origin/main, last moved 15 days ago")
        self.assertIn("1 commit is missing from origin/main, last moved", self.verdict(printed, sketch))
        self.assertEqual(self.shop.branches(), {"main", "gift-note"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart"})
        self.assertEqual((search.exists(), sketch.exists()), (False, True))


class RemoteTest(ShopTest):
    def test_a_reference_to_a_deleted_remote_branch_goes_unless_it_is_the_only_copy(self):
        for name, number in (("merged", 1), ("squashed", 7), ("copied", 3), ("only-copy", 5), ("twin", 5)):
            self.shop.branch(name, number)
        self.shop.git("merge", "--quiet", "--squash", "squashed")
        self.shop.commit("Price product 7")
        self.shop.merge("merged")
        self.shop.git("branch", "--delete", "--force", "merged", "squashed", "only-copy", "twin")
        for name in ("merged", "squashed", "copied", "only-copy", "twin"):
            self.shop.git("update-ref", "-d", f"refs/heads/{name}", folder=self.shop.remote)
        self.shop.git("config", "fetch.prune", "true")
        printed = self.shop.delete_all()
        references = self.shop.git("for-each-ref", "--format=%(refname:lstrip=3)", "refs/remotes").splitlines()
        self.assertEqual(set(references) - {"HEAD"}, {"main", "only-copy", "twin"})
        self.assertIn("no other branch holds its work: 1 commit is missing from origin/main",
                      self.verdict(printed, "origin/only-copy"))
        self.assertIn("copied", self.shop.branches())

    def test_a_stale_reference_in_the_way_of_a_new_branch_blocks_nothing(self):
        self.shop.finished("cart", "search")
        self.shop.git("update-ref", "-d", "refs/heads/cart", folder=self.shop.remote)
        self.shop.git("update-ref", "refs/heads/cart/next", "main", folder=self.shop.remote)
        self.shop.delete_all()
        self.assertEqual(self.shop.branches(), {"main"})
        self.assertEqual(self.shop.remote_branches(), {"main", "cart/next"})
        self.shop.git("fetch", "--quiet")

    def test_a_deletion_on_the_remote_leaves_the_checks_before_a_push_out(self):
        self.shop.finished("cart")
        hook = self.shop.write(".git/hooks/pre-push", "#!/bin/sh\necho '1 test failed' | tee report.txt\nexit 1\n")
        hook.chmod(0o755)
        self.shop.delete_all()
        self.assertEqual(self.shop.remote_branches(), {"main"})
        self.assertFalse((self.shop.root / "report.txt").exists())

    def test_deleting_starts_from_the_latest_state_of_the_remote(self):
        self.shop.branch("cart", 1)
        colleague = self.shop.root.parent / "colleague"
        self.shop.git("clone", "--quiet", str(self.shop.remote), str(colleague))
        self.shop.git("merge", "--quiet", "--no-ff", "origin/cart", folder=colleague)
        self.shop.git("push", "--quiet", folder=colleague)
        self.assertIn("1 commit is missing from origin/main", self.verdict(self.shop.run(), "cart"))
        self.assertIn("merged into origin/main with", self.verdict(self.shop.delete_all(), "cart"))

    def test_when_the_remote_does_not_answer_nothing_goes(self):
        self.shop.finished("cart")
        shutil.move(self.shop.remote, self.shop.remote.with_name("moved.git"))
        with contextlib.redirect_stderr(io.StringIO()) as complaint:
            self.assertEqual(self.shop.delete_all(), "")
        self.assertIn("does not appear to be a git repository", complaint.getvalue())
        self.assertEqual(self.shop.branches(), {"main", "cart"})

    def test_offline_the_list_goes_by_the_default_branch_git_remembers(self):
        self.shop.finished("cart")
        self.shop.git("remote", "set-head", "origin", "main")
        shutil.move(self.shop.remote, self.shop.remote.with_name("moved.git"))
        self.assertIn("merged into origin/main", self.verdict(self.shop.run(), "cart"))

    def test_the_remote_can_have_any_name(self):
        self.shop.finished("cart")
        self.shop.git("remote", "rename", "origin", "github")
        self.assertIn("merged into github/main", self.verdict(self.shop.delete_all(), "cart"))
        self.assertEqual(self.shop.remote_branches(), {"main"})

    def test_without_a_remote_an_unknown_default_branch_stops_the_run(self):
        self.shop.branch("cart")
        self.shop.git("remote", "remove", "origin")
        self.shop.git("branch", "--move", "main", "storefront")
        with contextlib.redirect_stderr(io.StringIO()) as complaint:
            self.assertEqual(self.shop.delete_all(), "")
        self.assertIn("the default branch is unknown", complaint.getvalue())
        self.assertEqual(self.shop.branches(), {"storefront", "cart"})


class WorktreeTest(ShopTest):
    def test_a_clean_and_idle_worktree_goes_with_its_branch(self):
        cart, detached = self.shop.worktree("cart"), self.shop.worktree("old", "--detach", "main")
        self.shop.delete_all()
        self.assertFalse(cart.exists() or detached.exists())
        self.assertEqual(self.shop.git("worktree", "list", "--porcelain").count("worktree "), 1)
        self.assertEqual(self.shop.branches(), {"main"})

    def test_a_worktree_whose_folder_was_renamed_can_be_repaired(self):
        cart = self.shop.worktree("cart")
        renamed = cart.rename(cart.with_name("basket"))
        self.assertIn("its folder is missing", self.verdict(self.shop.delete_all(), cart))
        self.shop.git("worktree", "repair", str(renamed))
        self.assertEqual(self.shop.git("status", "--short", folder=renamed), "")
        self.assertEqual(self.shop.branches(), {"main", "cart"})

    def test_a_worktree_with_work_in_it_stays_with_its_branch(self):
        self.shop.write("prices.local", "from the main folder")
        self.shop.git("config", "status.showUntrackedFiles", "no")
        names = ("changed", "untracked", "skipped", "assumed", "ignored", "edited", "rebasing", "abandoned", "reset")
        folders = [self.shop.worktree(name) for name in names]
        changed, untracked, skipped, assumed, ignored, edited, rebasing, abandoned, reset = folders
        self.shop.write("catalog.txt", "changed", changed)
        self.shop.write("idea.txt", "untracked", untracked)
        for folder, flag in ((skipped, "--skip-worktree"), (assumed, "--assume-unchanged")):
            self.shop.git("update-index", flag, "catalog.txt", folder=folder)
            self.shop.write("catalog.txt", "hidden", folder)
        self.shop.write("plan.local", "ignored", ignored)
        self.shop.write("prices.local", "edited there", edited)
        self.shop.git("-c", "sequence.editor=echo break >", "rebase", "--interactive", "HEAD", folder=rebasing)
        self.shop.git("switch", "--quiet", "--detach", folder=abandoned)
        self.shop.reprice(1, "1 euro", abandoned)
        left_behind = self.shop.git("rev-parse", "HEAD", folder=abandoned)[:7]
        self.shop.git("switch", "--quiet", "abandoned", folder=abandoned)
        self.shop.reprice(2, "2 euro", reset)
        dropped = self.shop.git("rev-parse", "HEAD", folder=reset)[:7]
        self.shop.git("update-ref", leftovers.DELETED, dropped)  # until the next deletion moves this reference
        self.shop.git("reset", "--quiet", "--hard", "HEAD~1", folder=reset)
        self.shop.age(*folders)
        os.utime(edited / "prices.local", (0, 0))  # a moved file keeps a date older than the worktree
        printed = self.shop.delete_all()
        reasons = {changed: "uncommitted changes", untracked: "untracked files",
                   skipped: "overlook the changes in catalog.txt", assumed: "overlook the changes in catalog.txt",
                   ignored: "ignored file plan.local exists nowhere else", edited: "ignored file prices.local",
                   rebasing: "a rebase, a merge or a bisect is waiting",
                   abandoned: f"commit {left_behind}, left behind", reset: f"commit {dropped}, left behind"}
        for folder, reason in reasons.items():
            with self.subTest(folder.name):
                self.assertTrue(folder.exists())
                self.assertIn(reason, self.verdict(printed, folder))
        self.assertEqual(self.shop.branches(), {"main", *names})

    def test_a_worktree_with_a_file_in_a_submodule_folder_stays(self):
        library = self.shop.root.parent / "library"
        self.shop.git("init", "--quiet", str(library))
        self.shop.write("prices.txt", "one euro", library)
        self.shop.commit("Open the library", library)
        self.shop.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(library), "library")
        self.shop.commit("Price with the library")
        self.shop.push()
        cart, search = self.shop.worktree("cart"), self.shop.worktree("search")
        self.shop.write("library/draft.md", "a week of notes", cart)
        self.shop.age(cart)
        self.assertEqual(self.shop.git("status", "--porcelain", "--untracked-files=all", "--ignored", folder=cart), "")
        self.assertIn("the folder of its submodule library holds files", self.verdict(self.shop.delete_all(), cart))
        self.assertTrue((cart / "library/draft.md").exists())
        self.assertFalse(search.exists())

    def test_an_ignored_folder_goes_only_when_a_tool_writes_it_again(self):
        ignored = (".build/", "/build/", "data/", "/dist/*", "/engine/build/", "*.local", "node_modules/", "target/")
        self.shop.write(".gitignore", "\n".join(ignored) + "\n")
        self.shop.write("package.json", "{}")
        self.shop.write("engine/Cargo.toml", "[package]")
        self.shop.write("desktop/package.json", "{}")
        self.shop.write("desktop/build/icon.svg", "<svg/>")
        self.shop.commit("Pack the shop")
        self.shop.push()
        names = ("packed", "thesis", "labels", "keys", "site", "library")
        folders = [self.shop.worktree(name) for name in names]
        packed, thesis, labels, keys, site, library = folders
        for name in ("build/main.js", "dist/cart/index.js", "engine/target/debug/engine"):
            self.shop.write(name, "made by a tool", packed)
        self.shop.write("engine/build/notes.md", "made by hand", thesis)
        self.shop.write("data/target/labels.csv", "made by hand", labels)
        self.shop.write("desktop/build/keys.local", "made by hand", keys)
        for repository in (packed / ".build/checkouts/parser", site / "dist/site", library / "node_modules/library"):
            self.shop.git("init", "--quiet", str(repository))
            self.shop.write("draft.md", "a repository of its own", repository)
        self.shop.age(*folders)
        printed = self.shop.delete_all()
        self.assertFalse(packed.exists())
        for folder, reason in {thesis: "its ignored file engine/build/notes.md exists nowhere else",
                               labels: "its ignored file data/target/labels.csv exists nowhere else",
                               keys: "its ignored file desktop/build/keys.local exists nowhere else",
                               site: "its ignored folder dist/site/ is a repository of its own",
                               library: "its ignored folder node_modules/library/ is a repository of its own"}.items():
            with self.subTest(folder.name):
                self.assertIn(reason, self.verdict(printed, folder))
                self.assertTrue(folder.exists())

    def test_a_worktree_with_an_operation_of_git_waiting_in_it_stays(self):
        markers = ("rebase-merge", "rebase-apply", "sequencer", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                   "BISECT_LOG")
        folders = [self.shop.worktree(f"waiting-{number}") for number in range(len(markers))]
        for folder, marker in zip(folders, markers):
            self.shop.write(f".git/worktrees/{folder.name}/{marker}", self.shop.git("rev-parse", "HEAD") + "\n")
        printed = self.shop.delete_all()
        for folder, marker in zip(folders, markers):
            with self.subTest(marker):
                self.assertIn("a rebase, a merge or a bisect is waiting", self.verdict(printed, folder))

    @unittest.skipIf(os.getuid() == 0, "root reads every folder")
    def test_a_worktree_with_a_folder_nobody_can_read_stays(self):
        cart = self.shop.worktree("cart")
        photos = self.shop.write("photos.local/cart.txt", "a photo", cart).parent
        self.shop.age(cart)
        photos.chmod(0)
        self.addCleanup(photos.chmod, 0o755)
        self.assertIn("it cannot be checked", self.verdict(self.shop.delete_all(), cart))

    def test_a_worktree_stays_when_a_filter_hides_a_change_from_git_status(self):
        for name, command in {"results.clean": "sed /result/d", "results.smudge": "cat", "shifted.clean": "tr a-z b-za",
                              "shifted.smudge": "tr b-za a-z", "lfs.clean": "echo pointer", "lfs.smudge": "cat"}.items():
            self.shop.git("config", f"filter.{name}", command)
        self.shop.write(".gitattributes", "*.txt filter=results\nprices.txt filter=shifted\nphoto.txt filter=lfs\n")
        for name, text in {"sales.txt": "sum the sales\n", "prices.txt": "one euro\n", "photo.txt": "a photo\n"}.items():
            self.shop.write(name, text)
        (self.shop.root / "latest.txt").symlink_to("sales.txt")
        self.shop.commit("Sum the sales")
        self.shop.push()
        computed, decorated = self.shop.worktree("computed"), self.shop.worktree("decorated")
        self.shop.write("sales.txt", "sum the sales\nresult: 42 euro\n", computed)
        self.shop.write("photo.txt", "another photo\n", decorated)
        for folder in (computed, decorated):
            self.shop.git("add", "--all", folder=folder)
            self.shop.age(folder)
        self.assertIn("hides from git the content of sales.txt", self.verdict(self.shop.delete_all(), computed))
        self.assertTrue(computed.exists())
        self.assertFalse(decorated.exists())

    def test_a_worktree_goes_when_its_files_and_commits_are_elsewhere_or_replaced(self):
        self.shop.write("same.local", "from the main folder")
        cart = self.shop.worktree("cart")
        self.shop.write("same.local", "from the main folder", cart)
        self.shop.write("node_modules/cart/index.js", "installed", cart)
        (cart / "link.local").symlink_to(self.shop.root / "same.local")
        self.shop.reprice(1, "1 euro", cart)
        # A user may have git show the signature of each commit in every log.
        self.shop.program("gpg", r"printf '\n[GNUPG:] SIG_CREATED \n' >&2; echo '-----BEGIN PGP SIGNATURE-----'")
        self.shop.git("config", "log.showSignature", "true")
        self.shop.git("commit", "--quiet", "--gpg-sign", "--amend", "--message", "Price the cart", folder=cart)
        self.shop.git("config", "filter.results.clean", "cat")
        self.shop.write(".git/info/attributes", ".gitignore filter=results\n")
        self.shop.git("sparse-checkout", "set", "--no-cone", "/catalog.txt", folder=cart)
        self.assertFalse((cart / ".gitignore").exists())
        self.shop.merge("cart")
        self.shop.age(cart)
        self.shop.delete_all()
        self.assertFalse(cart.exists())

    def test_a_locked_an_unmerged_and_a_long_lived_worktree_stay(self):
        locked, staging = self.shop.worktree("locked"), self.shop.worktree("staging")
        self.shop.git("worktree", "lock", "--reason", "an agent at work", str(locked))
        unmerged = self.shop.worktree("unmerged", "--detach", "main")
        self.shop.reprice(1, "1 euro", unmerged)
        self.shop.age(unmerged)
        printed = self.shop.delete_all()
        self.assertIn("it is locked (an agent at work)", self.verdict(printed, locked))
        self.assertIn("1 commit is missing from origin/main", self.verdict(printed, unmerged))
        self.assertIn("its branch staging stays", self.verdict(printed, staging))
        self.assertEqual(self.shop.git("worktree", "list", "--porcelain").count("worktree "), 4)
        self.assertIn("locked", self.shop.branches())

    def test_a_stash_made_on_no_branch_keeps_the_detached_worktrees(self):
        detached = self.shop.worktree("old", "--detach", "main")
        self.shop.write("catalog.txt", "half an idea", detached)
        self.shop.git("stash", "push", "--quiet", folder=detached)
        self.shop.age(detached)
        self.assertIn("a stash was made on a detached commit", self.verdict(self.shop.delete_all(), detached))

    def test_a_worktree_used_in_the_last_days_stays(self):
        written, moved, waiting, left = (self.shop.worktree(name) for name in ("written", "moved", "waiting", "left"))
        os.utime(written / "catalog.txt", (YESTERDAY, YESTERDAY))
        self.shop.git("switch", "--quiet", "--detach", folder=moved, moment=YESTERDAY)
        self.shop.git("switch", "--quiet", "moved", folder=moved, moment=YESTERDAY)
        self.shop.age(moved)
        # A session keeps its transcript under the project it started in, wherever it moves.
        for name, folder, moment in (("shop/subagents/today", waiting / "docs", YESTERDAY), ("shop/old", left, LONG_AGO)):
            transcript = self.shop.sessions / f"{name}.jsonl"
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text("".join(json.dumps({"cwd": str(place)}, separators=(",", ":")) + "\n"
                                          for place in (self.shop.root, folder, self.shop.root)))
            os.utime(transcript, (moment, moment))
        printed = self.shop.delete_all()
        for folder in (written, moved, waiting):
            with self.subTest(folder.name):
                self.assertIn("it was used 1 day ago", self.verdict(printed, folder))
        self.assertEqual(self.shop.branches(), {"main", "written", "moved", "waiting"})

    @unittest.skipUnless(shutil.which("lsof"), "needs lsof")
    def test_a_worktree_a_process_works_in_stays(self):
        (self.shop.programs / "lsof").unlink()
        used, free = self.shop.worktree("used"), self.shop.worktree("free")
        self.shop.write("node_modules/cart/index.js", "installed", used)
        self.shop.age(used)
        server = subprocess.Popen(["sleep", "60"], cwd=used / "node_modules/cart")
        try:
            printed = self.shop.delete_all()
        finally:
            server.terminate()
            server.wait()
        self.assertIn("a running process works in it", self.verdict(printed, used))
        self.assertTrue(used.exists())
        self.assertFalse(free.exists())

    def test_worktrees_go_only_when_the_running_processes_are_in_sight(self):
        cart = self.shop.worktree("cart")
        hidden = "a sandbox hides the running processes"
        self.assertIn(hidden, self.verdict(self.shop.delete_all(CLAUDE_PID="4242"), cart))
        with mock.patch.object(leftovers.os, "access", return_value=False):
            self.assertIn(hidden, self.verdict(self.shop.delete_all(), cart))
        with mock.patch.object(leftovers, "lsof", side_effect=FileNotFoundError("lsof")):
            self.assertIn("it cannot be checked", self.verdict(self.shop.delete_all(), cart))
        self.assertTrue(cart.exists())
        self.shop.program("lsof", 'case "$*" in *"-p 4242") echo 4242;; esac')
        self.shop.delete_all(CLAUDE_PID="4242")
        self.assertFalse(cart.exists())

    def test_a_branch_stays_when_git_refuses_to_remove_its_worktree(self):
        cart = self.shop.worktree("cart")
        (self.shop.root / ".git/worktrees/shop-cart/modules/payments").mkdir(parents=True)
        printed = self.shop.delete_all()
        self.assertIn("deleting it failed", self.verdict(printed, cart))
        self.assertIn(f"it is checked out in {cart}", self.verdict(printed, "cart"))
        self.assertEqual(self.shop.branches(), {"main", "cart"})


class ListingTest(ShopTest):
    def test_without_the_flag_nothing_changes(self):
        self.shop.branch("cart", 1, 3)
        self.shop.reprice(20, "sold out")
        self.shop.reprice(18, "sold out")
        self.shop.git("merge", "--quiet", "--squash", "cart")
        self.shop.commit("Price products 1 and 3")
        self.shop.reprice(16, "sold out")
        self.shop.push()
        search = self.shop.worktree("search")

        def files() -> dict[str, bytes]:
            return {str(path): path.read_bytes() for path in self.shop.root.parent.rglob("*") if path.is_file()}

        before = files()
        printed = self.shop.run()
        self.assertEqual(files(), before)
        going = re.findall(r"^- (.*) at \w{12}: ", printed.split("Stay:")[0], re.M)
        self.assertEqual(going, [f"worktree {search}", "branch cart", "branch search", "remote branch origin/cart"])
        self.assertNotIn("undo", printed)

    def test_a_longer_history_takes_no_more_git_processes(self):
        self.shop.branch("cart", 1, 3)
        n_of_processes = []
        for price in ("sold out", "5 euro"):
            for number in range(5, 11):
                self.shop.reprice(number, price)
            self.shop.push()
            with mock.patch.object(leftovers, "attempt", wraps=leftovers.attempt) as attempt:
                self.assertIn("2 commits are missing", self.verdict(self.shop.run(), "cart"))
            n_of_processes.append(attempt.call_count)
        self.assertEqual(*n_of_processes)

    def test_an_empty_list_says_so(self):
        self.assertEqual(self.shop.run(),
                         "Can go, by origin/main as it is in this clone:\n- nothing\nStay:\n- nothing\n")
        self.assertEqual(self.shop.run("--delete", "cart"),
                         "Deleted, and each undo works for 30 days:\n- nothing\nStay:\n- nothing\n"
                         "Not in the list:\n- cart\n")


if __name__ == "__main__":
    unittest.main()
