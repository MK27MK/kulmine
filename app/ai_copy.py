"""The AI copy of the vault: a git worktree beside the vault where the agent edits notes, and the user's review of it.

The user's vault is a git repository whose checked-out branch (`main`) only the user writes. The agent works in the
AI copy, `<vault>-ai` beside the vault, on one `ai/<topic>` branch per piece of work and one commit per change. The
user reviews each branch from the Context screen or `kulmine vault ai`: merges the whole branch or single commits into
the vault, discards the branch, or reverts a merge already done. kulmine's search reads only the vault, so the agent
never builds on an unmerged change.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

BRANCH_PREFIX = "ai/"
COPY_SUFFIX = "-ai"
MERGE_SUBJECT = "Merge AI changes from "
PICKED_TRAILER = "cherry picked from commit"
FIELD = "\x1f"
RECORD = "\x1e"
N_OF_MERGES = 10
REDO = "Discard the branch and ask the agent to redo the change on your current notes."


class Invalid(Exception):
    """A request the vault's git history cannot satisfy; the message says why, for the user."""


class Refused(Invalid):
    """A merge or undo that git stopped on the user's own edits: a normal outcome, the vault as it was."""


def git(repository: Path, *arguments: str) -> str:
    """The standard output of `git` run in `repository`; raises Invalid with git's message when it fails."""
    completed = subprocess.run(["git", "-C", str(repository), *arguments], capture_output=True, text=True)
    if completed.returncode != 0:
        raise Invalid((completed.stderr or completed.stdout).strip() or f"git {arguments[0]} failed")
    return completed.stdout


def refusal(vault: Path, operation: str, error: Invalid, change: str, conflict_step: str) -> Refused:
    """Undo a merge, cherry-pick or revert that git stopped, so the vault is as it was, and say in the user's terms
    which notes stopped it and the user's next step."""
    conflicting_paths = subprocess.run(["git", "-C", str(vault), "diff", "--name-only", "--diff-filter=U"],
                                       capture_output=True, text=True).stdout.split("\n")
    subprocess.run(["git", "-C", str(vault), operation, "--abort"], capture_output=True)
    message = str(error)
    unsaved_paths = re.findall(r"(?m)^\t(.+)$", message)
    if "would be overwritten" in message and unsaved_paths:
        return Refused(f"{change} changes notes you edited after the last commit of your vault "
                       f"({', '.join(unsaved_paths)}): commit them, or wait for Obsidian Git's next backup, then "
                       "try again.")
    named_paths = [path for path in conflicting_paths if path]
    if named_paths:
        return Refused(f"{change} and your own edits change the same lines of {', '.join(named_paths)}, so your "
                       f"vault stays as it was. {conflict_step}")
    return Refused(f"git refused {change}, and your vault is unchanged: {message}")


def is_repository(vault: Path) -> bool:
    """Whether the vault is the top folder of a git repository."""
    try:
        return Path(git(vault, "rev-parse", "--show-toplevel").strip()).resolve() == vault.resolve()
    except (Invalid, OSError):
        return False


def vault_branch(vault: Path) -> str:
    """The branch the vault has checked out: the branch the user writes and merges into."""
    branch = git(vault, "branch", "--show-current").strip()
    if not branch:
        raise Invalid("the vault has no branch checked out: check out its main branch first")
    return branch


def copy_path(vault: Path) -> Path:
    """The AI copy's folder: beside the vault, with the vault's name and `-ai`."""
    return vault.parent / f"{vault.name}{COPY_SUFFIX}"


def ensure_copy(vault: Path) -> Path:
    """The AI copy, created as a worktree of the vault's repository when it is missing."""
    if not is_repository(vault):
        raise Invalid(f"{vault} is not a git repository: run `git init` in it and commit the notes first")
    copy = copy_path(vault)
    if not (copy / ".git").exists():
        git(vault, "worktree", "add", "--detach", str(copy), vault_branch(vault))
    return copy


def slug(topic: str) -> str:
    """A branch name's part from the user's or the agent's words: lowercase, words joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", topic.casefold()).strip("-")[:60]


def start(vault: Path, topic: str) -> dict:
    """Check out a new `ai/<topic>` branch in the AI copy, from the vault's branch as it is now."""
    name = slug(topic.removeprefix(BRANCH_PREFIX))
    if not name:
        raise Invalid("the branch needs a topic of letters or digits")
    copy = ensure_copy(vault)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(f"the AI copy at {copy} has uncommitted changes: commit them on their branch first")
    branch = BRANCH_PREFIX + name
    git(copy, "checkout", "-q", "-b", branch, vault_branch(vault))
    return {"branch": branch, "copy": str(copy)}


def ai_branches(vault: Path) -> list[str]:
    refs = git(vault, "for-each-ref", "--format=%(refname:short)", f"refs/heads/{BRANCH_PREFIX}")
    return sorted(line for line in refs.splitlines() if line)


def checked_branch(vault: Path, branch: str) -> str:
    """`branch` when it is one of the AI copy's branches; raises Invalid otherwise."""
    if branch not in ai_branches(vault):
        raise Invalid(f"{branch} is not a branch of the AI copy")
    return branch


def commits(vault: Path, revision_range: str) -> list[dict]:
    """The commits of `revision_range`, oldest first, with the number of notes each changes."""
    log = git(vault, "log", "--reverse", "--date=iso-strict", f"--format=%H{FIELD}%s{FIELD}%ad", "--shortstat",
              revision_range)
    commit_entries: list[dict] = []
    for line in log.splitlines():
        if FIELD in line:
            sha, subject, date = line.split(FIELD)
            commit_entries.append({"commit": sha, "subject": subject, "date": date, "n_of_files": 0})
        elif line.strip() and commit_entries:
            n_of_files = re.match(r"\s*(\d+) files? changed", line)
            commit_entries[-1]["n_of_files"] = int(n_of_files.group(1)) if n_of_files else 0
    return commit_entries


def pending_commits(vault: Path, branch: str) -> list[dict]:
    """The commits of the branch the vault still lacks, oldest first: a commit merged on its own gets a new id in
    the vault, so `git cherry` matches commits by their changes."""
    unmerged_commit_ids = {line[2:] for line in git(vault, "cherry", vault_branch(vault), branch).splitlines()
                if line.startswith("+ ")}
    return [entry for entry in commits(vault, f"{vault_branch(vault)}..{branch}") if entry["commit"] in unmerged_commit_ids]


def merges(vault: Path) -> list[dict]:
    """The latest AI changes merged into the vault, newest first: whole branches and single commits."""
    log = git(vault, "log", vault_branch(vault), "-n", "400", "--date=iso-strict",
              f"--format=%H{FIELD}%s{FIELD}%ad{FIELD}%b{RECORD}")
    merge_entries = []
    reverted_commit_ids: set[str] = set()
    for record in log.split(RECORD):
        if FIELD not in record:
            continue
        sha, subject, date, body = record.strip("\n").split(FIELD, 3)
        # The log runs newest first, so a revert comes before the change it undoes.
        reverted_commit_ids.update(re.findall(r"This reverts commit ([0-9a-f]{40})", body))
        if subject.startswith(MERGE_SUBJECT) or PICKED_TRAILER in body:
            merge_entries.append({"commit": sha, "subject": subject, "date": date,
                                  "reverted": sha in reverted_commit_ids})
        if len(merge_entries) == N_OF_MERGES:
            break
    return merge_entries


def status(vault: Path) -> dict:
    """The AI copy and its branches, each with the commits the vault lacks, and the latest merges."""
    if not is_repository(vault):
        return {"repository": False, "copy": None, "branches": [], "merges": []}
    branch = vault_branch(vault)
    copy = copy_path(vault)
    has_copy = (copy / ".git").exists()
    checked_out = git(copy, "branch", "--show-current").strip() if has_copy else ""
    branches = []
    for name in ai_branches(vault):
        branches.append({"branch": name, "commits": pending_commits(vault, name),
                         "n_of_files": len(changed_files(vault, name)), "checked_out": name == checked_out})
    return {"repository": True, "vault_branch": branch, "copy": str(copy) if has_copy else None,
            "branches": branches, "merges": merges(vault)}


def checked_commit(vault: Path, branch: str, commit: str) -> str:
    """`commit` when the branch has it and the vault lacks it; raises Invalid otherwise."""
    if commit not in {entry["commit"] for entry in pending_commits(vault, branch)}:
        raise Invalid(f"{commit[:7]} is not a commit of {branch} still to merge")
    return commit


def commit_files(vault: Path, commit: str) -> list[dict]:
    """The notes one commit changes, with the lines added and removed in each."""
    files = []
    for line in git(vault, "show", "--numstat", "--format=", commit).splitlines():
        added, removed, path = line.split("\t", 2)
        files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                      "removed": int(removed) if removed.isdigit() else 0})
    return files


def changed_files(vault: Path, branch: str, commit: str = "") -> list[dict]:
    """The notes a branch's commits still to merge, or one of them, change, with the lines added and removed."""
    checked_branch(vault, branch)
    if commit:
        return commit_files(vault, checked_commit(vault, branch, commit))
    file_by_path: dict[str, dict] = {}
    for entry in pending_commits(vault, branch):
        for file in commit_files(vault, entry["commit"]):
            total = file_by_path.setdefault(file["path"], {"path": file["path"], "added": 0, "removed": 0})
            total["added"] += file["added"]
            total["removed"] += file["removed"]
    return sorted(file_by_path.values(), key=lambda file: file["path"])


def patch(vault: Path, branch: str, path: str, commit: str = "") -> str:
    """The unified diff of one note in a branch's commits still to merge, or in one of them, commit by commit."""
    checked_branch(vault, branch)
    if commit:
        return git(vault, "show", "--format=", checked_commit(vault, branch, commit), "--", path)
    return "".join(git(vault, "show", "--format=", entry["commit"], "--", path)
                   for entry in pending_commits(vault, branch))


def merge(vault: Path, branch: str, chosen_commits: list[str] | None = None) -> dict:
    """Merge the whole branch into the vault, or only `chosen_commits` of it in their order, and delete the branch
    once the vault has all of it. A conflict with the user's own edits stops the merge and leaves the vault as it
    was."""
    checked_branch(vault, branch)
    if chosen_commits:
        pending = [entry["commit"] for entry in pending_commits(vault, branch)]
        for commit in chosen_commits:
            checked_commit(vault, branch, commit)
        head_before = git(vault, "rev-parse", "HEAD").strip()
        subject_by_commit = {entry["commit"]: entry["subject"] for entry in pending_commits(vault, branch)}
        for commit in sorted(chosen_commits, key=pending.index):
            try:
                git(vault, "cherry-pick", "-x", commit)
            except Invalid as error:
                refused = refusal(vault, "cherry-pick", error, f'The change "{subject_by_commit[commit]}"', REDO)
                # The commits picked before this one go too: `--keep` keeps the user's unsaved edits.
                git(vault, "reset", "-q", "--keep", head_before)
                raise refused from error
    else:
        try:
            git(vault, "merge", "--no-ff", "-m", MERGE_SUBJECT + branch, branch)
        except Invalid as error:
            raise refusal(vault, "merge", error, f"The branch {branch}", REDO) from error
    if not chosen_commits or not pending_commits(vault, branch):
        return discard(vault, branch)
    return status(vault)


def discard(vault: Path, branch: str) -> dict:
    """Delete the branch and its unmerged commits; the AI copy lets go of it first if it has it checked out."""
    checked_branch(vault, branch)
    copy = copy_path(vault)
    if (copy / ".git").exists() and git(copy, "branch", "--show-current").strip() == branch:
        git(copy, "checkout", "-q", "--detach")
    git(vault, "branch", "-D", branch)
    return status(vault)


def revert(vault: Path, commit: str) -> dict:
    """Undo an AI change already merged into the vault with a new commit that reverses it."""
    if commit not in {entry["commit"] for entry in merges(vault) if not entry["reverted"]}:
        raise Invalid(f"{commit[:7]} is not one of the latest AI changes still in the vault")
    parents = git(vault, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    try:
        git(vault, "revert", "--no-edit", *(["-m", "1"] if len(parents) > 1 else []), commit)
    except Invalid as error:
        raise refusal(vault, "revert", error, "Undoing this change",
                      "Edit those notes back yourself, or ask the agent to.") from error
    return status(vault)
