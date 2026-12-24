#!/usr/bin/env python3
"""List the branches and worktrees that finished work left behind, and delete them by name.

    leftovers.py [--root DIR]                   lists every branch and worktree that can go, then every other, each with
                                                its commit (`cart@1a2b3c4d5e6f`) and its reason; changes nothing
    leftovers.py --delete NAME... [--root DIR]  fetches, deletes the named branches and worktrees that can still go and
                                                prints the command that undoes each deletion
    leftovers.py --delete NAME... --unmerged    the same for branches the user gave up, whose work the default branch
                                                lacks

Deleting work is the one mistake this script must never make: it deletes on proof, and any doubt keeps. With `--unmerged`
the user's word replaces the proof that the work was merged, for the commit the user judged: each name carries it, and a
branch at another commit stays. Every other check holds as before. The caller judges the names, since a branch that deploys
or holds a version looks as finished as a merged one. The reflog of refs/kulmine/deleted lists each deletion and keeps its
commit from `git gc`, so the undo works for 30 days.

Work is finished when the default branch holds it, the remote's when there is a remote, and has not reverted it since.
The proof is the content, since a squash or a rebase rewrites the commits.

Nobody uses it when for IDLE_DAYS no commit, file or Claude Code session has touched it and no process works in it. A
sandbox hides the other processes, so inside one every worktree stays.

What somebody brings back after its deletion stays while that log remembers it, also when the user gave it up before.

`git worktree remove` deletes without a word ignored files, files in the folder of a submodule, edits hidden from `git
status`, commits a reset or a detached HEAD left behind and a rebase in progress: a worktree that holds one of them stays.
"""

from __future__ import annotations

import argparse
import filecmp
import functools
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DAY = 24 * 3600
IDLE_DAYS = 7
DELETED = "refs/kulmine/deleted"
DETACHED = "(no branch)"  # the name a stash gives to a detached HEAD
# Branches a project keeps for a purpose of their own, though the default branch holds all their work.
LONG_LIVED = re.compile(r"main|master|trunk|dev(elop(ment)?)?|stag(e|ing)|prod(uction)?|live|preview|beta|next|canary"
                        r"|gh-pages|releases?([-/].*)?", re.I)
# Ignored files and folders that a tool writes again by itself.
REGENERATED = {"node_modules", ".venv", "venv", "__pycache__", ".next", ".nuxt", ".svelte-kit", ".turbo", ".vite",
               ".cache", ".gradle", ".build", "DerivedData", "Pods", ".tox", ".pytest_cache", ".mypy_cache",
               ".ruff_cache", ".eslintcache", ".DS_Store"}
# People give these names to folders of their own too: a tool writes one again only beside a file that sets the tool up.
SETUP_FILES_BY_OUTPUT_FOLDER = {
    "build": ("package.json", "pyproject.toml", "setup.py", "build.gradle", "build.gradle.kts", "CMakeLists.txt",
              "pubspec.yaml"),
    "coverage": ("package.json",),
    "dist": ("package.json", "pyproject.toml", "setup.py"),
    "target": ("Cargo.toml", "pom.xml", "build.sbt"),
}
IN_PROGRESS = ("rebase-merge", "rebase-apply", "sequencer", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
               "BISECT_LOG")


class GitError(Exception):
    """What git complained about."""


def attempt(folder: Path, *arguments: str, typed: str = "", **variables: str) -> subprocess.CompletedProcess[str]:
    """Run git without prompts, translated messages, signatures in the logs or the optional locks that disturb a session
    at work."""
    settings = {"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}
    return subprocess.run(["git", "-c", "log.showSignature=false", *arguments], cwd=folder, input=typed,
                          capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, **settings, **variables})


def git(folder: Path, *arguments: str, typed: str = "") -> str:
    completed = attempt(folder, *arguments, typed=typed)
    if completed.returncode:
        raise GitError(" ".join(completed.stderr.split()) or f"git {arguments[0]} failed")
    return completed.stdout.rstrip("\n")


def gh(folder: Path, *arguments: str) -> Any:
    """What GitHub's command line answers in a repository."""
    answer = subprocess.run(["gh", *arguments], cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=120, check=True)
    return json.loads(answer.stdout)


def lsof(*selection: str) -> str:
    """The numbers of the processes a selection finds."""
    return subprocess.run(["lsof", "-n", "-P", "-w", "-t", *selection], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=120).stdout.strip()


def split_name(name: str) -> tuple[str, str]:
    """The name and the commit of `cart@1a2b3c4d5e6f`. After a name alone the commit is empty."""
    name_alone, _, commit = name.rpartition("@")
    return (name_alone, commit) if name_alone and re.fullmatch("[0-9a-f]{7,40}", commit) else (name, "")


def is_recent(moment: float) -> bool:
    return time.time() - moment < IDLE_DAYS * DAY


def ago(moment: float) -> str:
    n_of_days = int((time.time() - moment) // DAY)
    return "less than a day ago" if n_of_days < 1 else f"{n_of_days} day{'s' if n_of_days > 1 else ''} ago"


def last_move(folder: Path, ref: str) -> float:
    """When a branch or a HEAD last moved, or its last commit's date once its log has expired."""
    logged = re.findall(r"@\{(\d+)\}$", git(folder, "log", "-g", "-1", "--date=unix", "--format=%gd", ref, "--"))
    committed = git(folder, "log", "-1", "--format=%ct", ref, "--")
    return max(int(moment) for moment in [committed, *logged])


def last_write(folder: Path) -> float:
    def stop(error: OSError) -> None:
        raise error

    return max(os.lstat(os.path.join(parent, name)).st_mtime
               for parent, folders, files in os.walk(folder, onerror=stop) for name in (".", *folders, *files))


def filtered_work(folder: Path) -> str | None:
    """The first file with content that a filter hides from `git status`, such as the results nbstripout cuts from a
    notebook: the file a checkout writes differs from it. Git LFS keeps the whole content of a file."""
    attributes = git(folder, "check-attr", "-z", "--stdin", "filter", typed=git(folder, "ls-files", "-z")).split("\0")
    names = [name for name, filter_name in zip(attributes[::3], attributes[2::3])
             if filter_name not in ("unspecified", "unset", "lfs")
             and (folder / name).is_file() and not (folder / name).is_symlink()]
    with tempfile.TemporaryDirectory() as checkout:
        git(folder, "checkout-index", "-z", "--stdin", f"--prefix={checkout}/", typed="\0".join(names))
        return next((name for name in names
                     if not filecmp.cmp(folder / name, Path(checkout, name), shallow=False)), None)


def submodule_work(folder: Path) -> str | None:
    """The first submodule whose folder holds anything. `git status` overlooks the files in the folder of a submodule nobody
    initialized there."""
    for entry in git(folder, "ls-files", "--stage", "-z").split("\0"):
        mode, _, name = entry.partition("\t")
        if mode.startswith("160000") and (folder / name).is_dir() and any((folder / name).iterdir()):
            return name
    return None


def is_regenerated(folder: Path, name: str) -> bool:
    """Whether a tool writes an ignored file of a worktree again by itself."""
    path = Path(name)  # relative, since the worktree itself may lie in a folder called `build`
    return not REGENERATED.isdisjoint(path.parts) or any(
        (folder / parent.parent / setup_file).is_file() for parent in path.parents
        for setup_file in SETUP_FILES_BY_OUTPUT_FOLDER.get(parent.name, ()))


def ignored_work(folder: Path, main_folder: Path) -> str | None:
    """The first ignored file that would be lost with a worktree. A file a tool writes again is no loss, nor a file the
    main folder has with the same content."""
    for name in filter(None, git(folder, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").split("\0")):
        path, original = folder / name, main_folder / name
        if name.endswith("/"):
            return f"its ignored folder {name} is a repository of its own"
        if path.is_symlink() or is_regenerated(folder, name):
            continue
        if not original.is_file() or not filecmp.cmp(path, original, shallow=False):
            return f"its ignored file {name} exists nowhere else"
    return None


def uncommitted_work(folder: Path, main_folder: Path) -> str | None:
    """The work a worktree holds beyond its commits, or None."""
    if git(folder, "status", "--porcelain", "--untracked-files=all"):
        return "it holds uncommitted changes or untracked files"
    git_folder = Path(git(folder, "rev-parse", "--absolute-git-dir"))
    if any((git_folder / name).exists() for name in IN_PROGRESS):
        return "a rebase, a merge or a bisect is waiting in it"
    for entry in git(folder, "ls-files", "-v", "-z").split("\0"):
        # Lower case marks --assume-unchanged, S marks --skip-worktree.
        if (entry[:1].islower() or entry[:1] == "S") and (folder / entry[2:]).exists():
            return f"git is told to overlook the changes in {entry[2:]}"
    submodule = submodule_work(folder)
    if submodule:
        return f"the folder of its submodule {submodule} holds files"
    filtered = filtered_work(folder)
    if filtered:
        return f"a filter hides from git the content of {filtered}"
    return ignored_work(folder, main_folder)


@dataclass
class Leftover:
    """A branch or a worktree with the verdict on it: it can go when it has no reason to stay."""
    kind: str
    name: str
    commit: str
    deletion: list[str]
    undo: str
    proof: str | None
    reason_to_stay: str | None = None

    @property
    def title(self) -> str:
        return f"{self.kind} {self.name}"

    def is_named(self, names: Iterable[tuple[str, str]]) -> bool:
        """Whether a name with its commit, or a name alone, means this one."""
        return any(name == self.name and self.commit.startswith(commit) for name, commit in names)


class Repository:
    """A repository, with the facts all the verdicts share."""

    def __init__(self, folder: Path, is_deleting: bool, trial_folder: str,
                 given_up: Iterable[tuple[str, str]] = ()) -> None:
        self.given_up = list(given_up)  # the branches and worktrees whose unmerged work the user gave up, with the commit
        self.worktrees = [dict(line.partition(" ")[::2] for line in entry.splitlines())
                          for entry in git(folder, "worktree", "list", "--porcelain").split("\n\n")]
        self.folder = Path(self.worktrees[0]["worktree"])  # the main one
        self.git_folder = self.folder / self.git("rev-parse", "--git-common-dir")
        remotes = self.git("remote").split()
        self.remote = "origin" if "origin" in remotes else remotes[0] if remotes else None
        self.default_name = self.find_default_name()
        if self.remote and is_deleting:
            self.git("fetch", self.remote, f"refs/heads/{self.default_name}")
        self.label = f"{self.remote}/{self.default_name}" if self.remote else self.default_name
        self.default = f"refs/remotes/{self.label}" if self.remote else f"refs/heads/{self.label}"
        self.mainline = set(self.git("rev-list", "--first-parent", self.default).splitlines())
        self.stale = self.find_stale_references()
        self.commit_by_remote_branch = {
            name: commit for name, commit, _ in self.references(f"refs/remotes/{self.remote}")
            if name != self.default_name and f"{self.remote}/{name}" not in self.stale}
        self.pull_requests = self.find_open_pull_requests()
        # A stash's subject is "WIP on cart: 1a2b3c4 Add a badge" or "On cart: a message".
        stashes = attempt(self.folder, "log", "-g", "--format=%gs", "refs/stash", "--").stdout
        self.stashed = set(re.findall(r"^(?:WIP on|On) ([^:]+): ", stashes, re.M))
        # A merge driver, `union` too, can drop one side's change without a conflict; made to fail, it is a conflict.
        drivers = attempt(self.folder, "config", "--name-only", "--get-regexp", r"^merge\..*\.driver$").stdout
        self.trial_merge = [argument for driver in ("merge.union.driver", *drivers.splitlines())
                            for argument in ("-c", f"{driver}=false")] + ["merge-tree", "--write-tree"]
        self.trial_objects = {"GIT_OBJECT_DIRECTORY": trial_folder,
                              "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(self.git_folder / "objects")}

    @functools.cached_property
    def deletion_times(self) -> dict[tuple[str, str], int]:
        """When this script last deleted each branch and worktree, by its title and its commit."""
        log = attempt(self.folder, "log", "-g", "--format=%ct%x09%P%x09%s", DELETED, "--").stdout
        entries = [line.split("\t", 2) for line in log.splitlines()]
        return {(title, commit): int(moment) for moment, commit, title in reversed(entries)}

    def return_after_deletion(self, leftover: Leftover, moved: float) -> str | None:
        """Why a branch or a worktree stays that somebody brought back after this script had deleted it."""
        deleted = self.deletion_times.get((leftover.title, leftover.commit))
        return f"it came back after its deletion {ago(deleted)}" if deleted and moved >= deleted else None

    @functools.cached_property
    def recent_sessions(self) -> list[tuple[Path, float]]:
        """Each folder a Claude Code session of the last days worked in, with the moment the session was last active. A
        session may wait days for the user in a folder it moved to: its transcript stays where the session started."""
        projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
        transcripts = [(path, path.stat().st_mtime) for path in projects.rglob("*.jsonl")]
        return [(Path(os.path.realpath(json.loads(folder))), moment)
                for path, moment in transcripts if is_recent(moment)
                for folder in set(re.findall(rb'"cwd":\s*("(?:[^"\\]|\\.)*")', path.read_bytes()))]

    def git(self, *arguments: str, typed: str = "") -> str:
        return git(self.folder, *arguments, typed=typed)

    def contains(self, ref: str, commit: str) -> bool:
        return attempt(self.folder, "merge-base", "--is-ancestor", commit, ref).returncode == 0

    def references(self, folder: str) -> list[tuple[str, str, str]]:
        """Name, commit and upstream of each branch in a folder of references."""
        listing = self.git("for-each-ref", "--format=%(refname)%09%(objectname)%09%(upstream)%09%(symref)", folder)
        entries = [line.split("\t") for line in listing.splitlines()]
        return [(ref[len(folder) + 1:], commit, upstream.replace(f"refs/remotes/{self.remote}/", "", 1))
                for ref, commit, upstream, symbolic in entries if not symbolic]

    def find_default_name(self) -> str:
        if self.remote:
            answer = attempt(self.folder, "ls-remote", "--symref", self.remote, "HEAD")
            remembered = attempt(self.folder, "symbolic-ref", f"refs/remotes/{self.remote}/HEAD").stdout
            found = (re.match(r"ref: refs/heads/(\S+)\tHEAD", answer.stdout)
                     or re.match(rf"refs/remotes/{re.escape(self.remote)}/(\S+)", remembered))
            if not found:
                raise GitError(" ".join(answer.stderr.split()) or f"{self.remote} does not tell its default branch")
            return found[1]
        names = [name for name, _, _ in self.references("refs/heads") if name in ("main", "master")]
        if not names:
            raise GitError("no remote and no branch called main or master: the default branch is unknown")
        return names[0]

    def find_stale_references(self) -> list[str]:
        """The remote-tracking references whose branch the remote has deleted."""
        listing = attempt(self.folder, "remote", "prune", "--dry-run", self.remote).stdout if self.remote else ""
        return re.findall(r"^ \* \[would prune\] (\S+)$", listing, re.M)

    def find_open_pull_requests(self) -> list[dict[str, str]] | None:
        """The two branches of each open pull request, or None when nobody can tell. A fork sends its pull requests to
        its parent. A remote in a folder has none."""
        address = attempt(self.folder, "config", "--get", f"remote.{self.remote}.url").stdout.strip()
        if not self.remote or (self.folder / address).exists():
            return []
        listing = ("pr", "list", "--state", "open", "--limit", "100000", "--json", "headRefName,baseRefName")
        try:
            pull_requests = gh(self.folder, *listing)
            repository = gh(self.folder, "repo", "view", "--json", "url,parent")
            parent, host = repository["parent"], repository["url"].split("/")[2]
            if parent:
                address_of_parent = f"{host}/{parent['owner']['login']}/{parent['name']}"
                pull_requests += gh(self.folder, *listing, "--repo", address_of_parent)
            return pull_requests
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    @functools.cache
    def landing(self, commit: str) -> str | None:
        """The first commit of the default branch that holds all the work up to a commit, or None.

        For a squash or a rebase the proof is a merge that changes nothing: a commit of the default branch that stays as
        it is when the work is merged into it already holds it all. Changes that cancel out prove nothing."""
        if self.contains(self.default, commit):
            later = self.git("rev-list", "--ancestry-path", "--topo-order", "--reverse", f"{commit}..{self.default}")
            return next(holder for holder in [commit, *later.splitlines()] if holder in self.mainline)
        base = attempt(self.folder, "merge-base", self.default, commit).stdout.strip()
        paths = self.git("diff-tree", "-r", "-z", "--name-only", base, commit) if base else ""
        if not paths:
            return None
        listing = self.git("--literal-pathspecs", "rev-list", "--first-parent", "--reverse", "--no-commit-header",
                           "--format=%H %T", "--stdin",
                           typed="\n".join([self.default, f"^{commit}", "--", *paths.split("\0")[:-1]]))
        candidates = [line.split(" ") for line in listing.splitlines()]
        # One process for all the merges: a thousand processes would take longer than a command may run.
        merges = attempt(self.folder, *self.trial_merge, "--stdin", "--name-only", "--no-messages",
                         typed="".join(f"{candidate} {commit}\n" for candidate, _ in candidates), **self.trial_objects)
        # Each merge prints 1 when it is clean, then its tree.
        verdicts = re.findall(r"([01])\0([0-9a-f]{40,})\0", merges.stdout)
        return next((candidate for (candidate, tree), verdict in zip(candidates, verdicts) if verdict == ("1", tree)),
                    None)

    def is_undone(self, commit: str) -> bool:
        """Whether the default branch has undone the work it held, as a revert does: undoing it once more changes
        nothing. Git older than 2.40 cannot tell, and calls the work finished: the history still holds it."""
        start = attempt(self.folder, "merge-base", f"{self.landing(commit)}^1", commit).stdout.strip() or commit
        trees = self.git("rev-parse", *(f"{ref}^{{tree}}" for ref in (self.default, start, commit))).splitlines()
        undoing = attempt(self.folder, *self.trial_merge, f"--merge-base={commit}", self.default, start,
                          **self.trial_objects)
        return undoing.stdout.strip() == trees[0] and trees[1] != trees[2]

    @functools.cache
    def proof(self, commit: str) -> str | None:
        """Where the default branch holds all the work up to a commit, or None."""
        landing = self.landing(commit)
        if not landing or self.is_undone(commit):
            return None
        if landing == commit:  # nobody committed to the branch, or a fast-forward merged it
            return f"it adds no commit to {self.label}"
        return f"merged into {self.label} with {landing[:7]}"

    def missing(self, commit: str) -> str:
        """Why the default branch does not hold the work up to a commit."""
        landing = self.landing(commit)
        if landing:
            return f"merged into {self.label} with {landing[:7]} and undone there since"
        n_of_commits = int(self.git("rev-list", "--count", f"{self.default}..{commit}"))
        is_local = self.remote and self.contains(f"refs/heads/{self.default_name}", commit)
        return (f"{n_of_commits} commit{'s are' if n_of_commits > 1 else ' is'} missing from {self.label}"
                + (f", merged only into the local {self.default_name}" if is_local else ""))

    def is_only_copy(self, commit: str) -> bool:
        """Whether no other branch or tag keeps the work up to a commit."""
        holders = set(self.git("for-each-ref", f"--contains={commit}", "--format=%(refname)",
                               "refs/heads", "refs/remotes", "refs/tags").splitlines())
        return not holders - {f"refs/remotes/{name}" for name in self.stale} and not self.proof(commit)

    def left_behind(self, folder: Path) -> str | None:
        """The latest commit that only the log of a worktree still leads to, since a reset or a checkout moved off it.
        An amend or a rebase wrote its commit again."""
        moves = [line.split(" ", 1) for line in git(folder, "log", "-g", "--format=%H %gs").splitlines()]
        commits = [commit for (_, move), (commit, _) in zip(moves, moves[1:])
                   if move.startswith(("reset: ", "checkout: "))]
        return next(filter(self.is_only_copy, dict.fromkeys(commits)), None)

    def reason_to_keep(self, branch: Leftover, name: str, ref: str, upstream: str = "") -> str | None:
        """Why a branch stays, wherever it is checked out. Its name here is the one it has in its own repository."""
        moved = last_move(self.folder, ref)
        return_after_deletion = self.return_after_deletion(branch, moved)
        if return_after_deletion:
            return return_after_deletion
        if not branch.proof and not branch.is_named(self.given_up):
            return f"{self.missing(branch.commit)}, last moved {ago(moved)}"
        if LONG_LIVED.fullmatch(name):
            return "its name marks a branch the project keeps"
        published = {name, upstream} - {self.default_name}  # many branches have the default one as upstream
        if self.pull_requests is None and published & self.commit_by_remote_branch.keys():
            return "it may have an open pull request, `gh` cannot tell"
        if any(published.intersection(branches.values()) for branches in self.pull_requests or []):
            return "it has an open pull request"
        if name in self.stashed:
            return "a stash was made on it"
        return f"it moved {ago(moved)}" if is_recent(moved) else None

    def branch(self, name: str, commit: str, upstream: str) -> Leftover:
        branch = Leftover("branch", name, commit, ["branch", "-D", name], f"git branch {shlex.quote(name)} {commit}",
                          self.proof(commit))
        branch.reason_to_stay = ("it is the default branch" if name == self.default_name
                                 else self.reason_to_keep(branch, name, f"refs/heads/{name}", upstream))
        return branch

    def worktree(self, entry: dict[str, str], branch: Leftover | None) -> Leftover:
        folder, commit = entry["worktree"], entry["HEAD"]
        undo = f"git worktree add {shlex.quote(folder)} {shlex.quote(branch.name) if branch else commit}"
        if branch:  # `git branch` fails when the branch is there, perhaps with commits made since
            undo = f"{branch.undo} 2>/dev/null; {undo}"
        worktree = Leftover("worktree", folder, commit, ["worktree", "remove", folder], undo, self.proof(commit))
        try:
            worktree.reason_to_stay = self.reason_to_keep_folder(worktree, entry, branch)
        except (GitError, OSError, subprocess.SubprocessError) as error:
            worktree.reason_to_stay = f"it cannot be checked: {error}"
        return worktree

    def reason_to_keep_folder(self, worktree: Leftover, entry: dict[str, str], branch: Leftover | None) -> str | None:
        folder = Path(worktree.name)
        if "locked" in entry:
            return f"it is locked ({entry['locked'] or 'without a reason'})"
        if branch and branch.reason_to_stay:
            return f"its branch {branch.name} stays"
        if not worktree.proof and not worktree.is_named(self.given_up):
            return self.missing(worktree.commit)
        if not folder.exists():
            return ("its folder is missing: after a move `git worktree repair <new folder>` finds it again, "
                    "after a deletion `git worktree prune` forgets it")
        if not branch and DETACHED in self.stashed:
            return "a stash was made on a detached commit, perhaps in it"
        moved = last_move(folder, "HEAD")
        reason = self.return_after_deletion(worktree, moved) or uncommitted_work(folder, self.folder)
        if reason:
            return reason
        left_behind = self.left_behind(folder)
        if left_behind:
            return f"commit {left_behind[:7]}, left behind there on no branch, exists nowhere else"
        sessions = [moment for used, moment in self.recent_sessions if used.is_relative_to(folder)]
        touched = max(moved, last_write(folder), *sessions)
        if is_recent(touched):
            return f"it was used {ago(touched)}"
        claude = os.environ.get("CLAUDE_PID")
        if not os.access(self.git_folder / "worktrees", os.W_OK) or claude and not lsof("-p", claude):
            return "a sandbox hides the running processes: outside it this script can tell whether one works there"
        return "a running process works in it" if lsof("+D", str(folder)) else None

    def remote_branch(self, name: str, commit: str, followers: list[Leftover]) -> Leftover:
        ref = f"refs/heads/{name}"
        # A deletion publishes no code, so a pre-push hook, often a whole test run, has nothing to check.
        branch = Leftover("remote branch", f"{self.remote}/{name}", commit,
                          ["push", "--no-verify", f"--force-with-lease={ref}:{commit}", self.remote, f":{ref}"],
                          f"git push {self.remote} {shlex.quote(f'{commit}:{ref}')}", self.proof(commit))
        branch.reason_to_stay = self.reason_to_keep(branch, name, f"refs/remotes/{self.remote}/{name}")
        if not branch.reason_to_stay and any(follower.reason_to_stay for follower in followers):
            branch.reason_to_stay = "a local branch that follows it stays"
        return branch

    def stale_reference(self, name: str) -> Leftover:
        ref = f"refs/remotes/{name}"
        commit = self.git("rev-parse", ref)
        reference = Leftover("reference", name, commit, ["update-ref", "-d", ref, commit],
                             f"git update-ref {shlex.quote(ref)} {commit}", f"{self.remote} has deleted its branch")
        reference.reason_to_stay = self.return_after_deletion(reference, last_move(self.folder, ref))
        if not reference.reason_to_stay and not reference.is_named(self.given_up) and self.is_only_copy(commit):
            reference.reason_to_stay = f"no other branch holds its work: {self.missing(commit)}"
        return reference

    def leftovers(self) -> Iterator[Leftover]:
        """Every worktree, branch and remote branch with its verdict. Each verdict reads the ones before it, so a caller
        that deletes along the way writes into a verdict why the leftover stays after all, before asking for the next."""
        branches = [(self.branch(name, commit, upstream), upstream)
                    for name, commit, upstream in self.references("refs/heads")]
        branch_by_name = {branch.name: branch for branch, _ in branches}
        for entry in self.worktrees:
            branch = branch_by_name.get(entry.get("branch", "").replace("refs/heads/", "", 1))
            worktree = self.worktree(entry, branch) if entry is not self.worktrees[0] else None
            if worktree:
                yield worktree
            if branch and not branch.reason_to_stay and (worktree is None or worktree.reason_to_stay):
                branch.reason_to_stay = f"it is checked out in {entry['worktree']}"
        yield from (branch for branch, _ in branches if branch.name != self.default_name)
        for name, commit in self.commit_by_remote_branch.items():
            followers = [branch for branch, upstream in branches if name in (branch.name, upstream)]
            yield self.remote_branch(name, commit, followers)
        yield from map(self.stale_reference, self.stale)

    def delete(self, leftover: Leftover) -> None:
        """Delete it, or write in its verdict why git refuses, as it does when the work changed after the verdict."""
        try:
            if leftover.kind == "branch" and self.git("rev-parse", f"refs/heads/{leftover.name}") != leftover.commit:
                raise GitError("it has just moved")
            # Git logs no update to an equal commit, so each deletion gets a commit of its own on top of the deleted one.
            entry = self.git("-c", "user.name=kulmine", "-c", "user.email=kulmine", "commit-tree", "-m", leftover.title,
                             "-p", leftover.commit, f"{leftover.commit}^{{tree}}")
            self.git("update-ref", "--create-reflog", "-m", leftover.title, DELETED, entry)
            self.git(*leftover.deletion)
        except GitError as error:
            leftover.reason_to_stay = f"deleting it failed: {error}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="leftovers.py", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--delete", nargs="+", metavar="NAME", default=[],
                        help="delete these if they can go, named as in the list: cart@1a2b3c4d5e6f")
    parser.add_argument("--unmerged", action="store_true",
                        help="with --delete: the user gave these up, though the default branch lacks their work")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository (default: the current folder)")
    options = parser.parse_args(argv)
    names = [split_name(name) for name in options.delete]
    if options.unmerged and not (names and all(commit for _, commit in names)):
        parser.error("--unmerged needs the names the user gave up after --delete, each with the commit they judged")
    going, staying, known_names = [], [], set()
    try:
        with tempfile.TemporaryDirectory() as trial_folder:
            repository = Repository(options.root, bool(names), trial_folder, names if options.unmerged else ())
            print("Deleted, and each undo works for 30 days:" if names
                  else f"Can go, by {repository.label} as it is in this clone:")
            for leftover in repository.leftovers():
                known_names.add(leftover.name)
                if names and leftover.name not in dict(names):
                    leftover.reason_to_stay = leftover.reason_to_stay or "it was not named"
                    continue
                if names and not leftover.is_named(names):
                    leftover.reason_to_stay = f"it has moved from {dict(names)[leftover.name]}, the commit you named"
                if names and not leftover.reason_to_stay:
                    repository.delete(leftover)
                if leftover.reason_to_stay:
                    staying.append(leftover)
                    continue
                going.append(leftover)
                print(f"- {leftover.title}@{leftover.commit[:12]}: "
                      + (leftover.proof or repository.missing(leftover.commit))
                      + (f"\n  undo: {leftover.undo}" if names else ""), flush=True)
    except (GitError, OSError) as error:
        print(f"leftovers.py: {error}", file=sys.stderr)
        return 1
    if not going:
        print("- nothing")
    print("Stay:")
    for leftover in staying:
        print(f"- {leftover.title}@{leftover.commit[:12]}: "
              + "; ".join(filter(None, [leftover.proof, leftover.reason_to_stay])))
    if not staying:
        print("- nothing")
    unknown_names = [name for name, _ in names if name not in known_names]
    if unknown_names:
        print("Not in the list:", *(f"- {name}" for name in unknown_names), sep="\n")
    return 1 if unknown_names else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
