"""The agent's branch of the vault: a git worktree beside the vault where the agent keeps its own version of the notes.

The user's vault is a git repository whose checked-out branch (`main`) only the user writes. The agent owns one
long-lived branch, `ai`, checked out in the AI copy, `<vault>-ai` beside the vault: there it indexes, lints, refactors
and adds notes as it sees fit, one commit per change, and nothing waits for the user. Before each piece of work
`open_copy` brings the user's latest notes into the branch, the user's text winning where both changed a line. The user
compares the two branches in Obsidian, and can copy single commits of the agent into the vault from the Context screen
or `kulmine vault ai`, and undo them. kulmine reads the user's knowledge only from the vault, and the agent's own notes
from the branch.

Once the vault's GitHub repository (`origin`) holds the `ai` branch, `sync` keeps it equal to the local one, so the
agent's notes reach the user's other computers and the cloud sessions (`cloud_vault`), and come back from there.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

AI_BRANCH = "ai"
# The prefix of the branches the agent opened per piece of work before it kept one branch: the first `open_copy` keeps the
# work of the branch the copy has checked out.
OLD_BRANCH_PREFIX = "ai/"
RETIRED_BRANCH_PREFIX = "ai-old/"
SYNC_SUBJECT = "Bring in the user's notes from "
UNSAVED_SUBJECT = "The user's notes not yet committed"
# The last snapshot of the user's notes merged into the agent's branch: a ref outside the branches, which no one checks
# out.
SNAPSHOT_REF = "refs/kulmine/user-snapshot"
# kulmine's own settings in the vault (excluded folders, lint skips): never a note of the user or of the agent.
KULMINE_FOLDER = ".kulmine"
COPY_SUFFIX = "-ai"
MERGE_SUBJECT = "Merge AI changes from "
PICKED_TRAILER = "cherry picked from commit"
FIELD = "\x1f"
RECORD = "\x1e"
N_OF_MERGES = 10
# The agent's branch as GitHub last showed it.
REMOTE_AI = f"refs/remotes/origin/{AI_BRANCH}"
REMOTE_SYNC_SUBJECT = "Bring in the agent's commits from GitHub"
NETWORK_TIMEOUT = 45
# The git setting that marks a clone made for a cloud session: only the notes are on its disk, and the user never
# writes there.
NOTES_ONLY = "kulmine.notesOnly"
REDO = "Ask the agent to redo the change on your current notes."


class Invalid(Exception):
    """A request the vault's git history cannot satisfy; the message says why, for the user."""


class Refused(Invalid):
    """A merge or undo that git stopped on the user's own edits: a normal outcome, the vault as it was."""


# Without it git writes a path with an accent ("attività") as escaped octal bytes in quotes.
GIT = ["git", "-c", "core.quotepath=false"]


def git(repository: Path, *arguments: str, env: dict[str, str] | None = None, check: bool = True,
        stdin: str | None = None) -> str | None:
    """The standard output of `git` run in `repository`; raises Invalid with git's message when it fails, or with
    `check` off returns None."""
    completed = subprocess.run([*GIT, "-C", str(repository), *arguments], capture_output=True, text=True, input=stdin,
                               env={**os.environ, **env} if env else None)
    if not check:
        return completed.stdout if completed.returncode == 0 else None
    if completed.returncode != 0:
        raise Invalid((completed.stderr or completed.stdout).strip() or f"git {arguments[0]} failed")
    return completed.stdout


def network_git(repository: Path, *arguments: str) -> str:
    """`git` for a command that reaches GitHub: it fails instead of asking for a password or waiting without end."""
    try:
        completed = subprocess.run([*GIT, "-C", str(repository), *arguments], capture_output=True, text=True,
                                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=NETWORK_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Invalid(f"git {arguments[0]} got no answer in {NETWORK_TIMEOUT} seconds") from None
    if completed.returncode != 0:
        raise Invalid(completed.stderr.strip() or f"git {arguments[0]} failed")
    return completed.stdout


def refusal(vault: Path, operation: str, error: Invalid, change: str, conflict_step: str) -> Refused:
    """Undo a merge, cherry-pick or revert that git stopped, so the vault is as it was, and say in the user's terms
    which notes stopped it and the user's next step."""
    conflicting_paths = subprocess.run([*GIT, "-C", str(vault), "diff", "--name-only", "--diff-filter=U"],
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


def is_notes_only(vault: Path) -> bool:
    return (git(vault, "config", "--get", NOTES_ONLY, check=False) or "").strip() == "true"


def commit_id(vault: Path, reference: str) -> str:
    """The commit `reference` points to; "" when there is none."""
    return (git(vault, "rev-parse", "-q", "--verify", reference, check=False) or "").strip()


def ensure_copy(vault: Path) -> Path:
    """The AI copy with the agent's branch checked out, created as a worktree of the vault's repository when it is
    missing; when only GitHub has the branch, it starts from there. A copy left on a branch under the old `ai/` prefix keeps its work: the agent's branch starts from it."""
    if not is_repository(vault):
        raise Invalid(f"{vault} is not a git repository: run `git init` in it and commit the notes first")
    copy = copy_path(vault)
    has_branch = bool(git(vault, "branch", "--list", AI_BRANCH).strip())
    if not (copy / ".git").exists():
        start_point = REMOTE_AI if commit_id(vault, REMOTE_AI) else vault_branch(vault)
        git(vault, "worktree", "add", "-q", "--no-checkout",
            *([str(copy), AI_BRANCH] if has_branch else ["--no-track", "-b", AI_BRANCH, str(copy), start_point]))
        # Before the checkout, so the excluded folders never touch the copy's disk.
        hide_excluded_folders(vault, copy)
        git(copy, "checkout", "-q", AI_BRANCH)
        return copy
    checked_out = git(copy, "branch", "--show-current").strip()
    if checked_out != AI_BRANCH:
        if git(copy, "status", "--porcelain").strip():
            raise Invalid(f"the AI copy at {copy} has uncommitted changes on {checked_out or 'no branch'}: commit "
                          "them first")
        start_point = git(copy, "rev-parse", "HEAD").strip() if checked_out.startswith(OLD_BRANCH_PREFIX) \
            else vault_branch(vault)
        git(copy, "checkout", "-q", "--detach")
        retire_old_branches(vault)
        git(copy, "checkout", "-q", *([AI_BRANCH] if has_branch else ["-b", AI_BRANCH, start_point]))
    return copy


def retire_old_branches(vault: Path) -> None:
    """Rename each branch under the old `ai/` prefix to `ai-old/`: git keeps no branch `ai` beside branches `ai/…`, and
    the renamed ones keep their commits for the user."""
    old_branches = git(vault, "for-each-ref", "--format=%(refname:short)", f"refs/heads/{OLD_BRANCH_PREFIX}").split()
    for old_branch in old_branches:
        git(vault, "branch", "-m", old_branch, RETIRED_BRANCH_PREFIX + old_branch.removeprefix(OLD_BRANCH_PREFIX))


def is_synced(vault: Path) -> bool:
    """Whether the agent's branch goes to GitHub: once GitHub has it, and always from a cloud session, whose computer
    is discarded with the session."""
    return bool(commit_id(vault, REMOTE_AI)) or is_notes_only(vault)


def fetch(vault: Path) -> None:
    """Fetch the vault's branches from GitHub. In a cloud session the user's branch moves forward too: only the user's
    computer writes it."""
    network_git(vault, "fetch", "-q", "origin")
    if is_notes_only(vault):
        network_git(vault, "merge", "-q", "--ff-only", f"refs/remotes/origin/{vault_branch(vault)}")


def merge_remote(vault: Path) -> None:
    """Merge into the agent's branch the commits another computer sent to GitHub; on a line both changed, this
    computer's text stays."""
    if not commit_id(vault, REMOTE_AI) or git(vault, "merge-base", "--is-ancestor", REMOTE_AI, AI_BRANCH,
                                              check=False) is not None:
        return
    copy = ensure_copy(vault)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(f"the AI copy at {copy} has uncommitted changes: commit them first")
    try:
        network_git(copy, "merge", "-q", "--no-edit", "-X", "ours", "-m", REMOTE_SYNC_SUBJECT, REMOTE_AI)
    except Invalid as error:
        subprocess.run([*GIT, "-C", str(copy), "merge", "--abort"], capture_output=True)
        raise Invalid(f"the agent's commits on GitHub and the ones here do not merge on their own: run `git -C {copy} "
                      f"merge {REMOTE_AI}`, settle the notes it names and commit. {error}") from error


def sync(vault: Path, first_push: bool = False) -> None:
    """Make the agent's branch here and on GitHub equal, when it goes there (`is_synced`). `first_push` sends it there
    the first time, and takes in the branch a cloud session may have sent before."""
    if not first_push and not is_synced(vault):
        return
    # Another session can push between the fetch and the push: the second round takes its commits in.
    for is_last_round in (False, True):
        fetch(vault)
        merge_remote(vault)
        if commit_id(vault, REMOTE_AI) == commit_id(vault, AI_BRANCH):
            return
        try:
            network_git(vault, "push", "-q", "origin", f"refs/heads/{AI_BRANCH}:refs/heads/{AI_BRANCH}")
            return
        except Invalid:
            if is_last_round:
                raise


def user_snapshot(vault: Path) -> str:
    """The commit that holds the user's notes as they are on disk, unsaved ones included, built in a temporary index
    so the user's index, branch and files stay as they are. Each one has as parents the vault's branch and the
    snapshot the agent's branch last took in: a merge then brings only what the user changed since that sync, and the
    agent's edits to a note the user left uncommitted survive. The vault's branch when nothing was ever unsaved."""
    # The user never writes in a clone with only the notes, and its missing attachments would read as deleted.
    if is_notes_only(vault):
        return vault_branch(vault)
    previous_snapshot = commit_id(vault, SNAPSHOT_REF)
    if previous_snapshot and git(vault, "merge-base", "--is-ancestor", previous_snapshot, AI_BRANCH, check=False) is None:
        previous_snapshot = ""
    if not previous_snapshot and not git(vault, "status", "--porcelain").strip():
        return vault_branch(vault)
    with tempfile.TemporaryDirectory() as folder:
        temporary_index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(vault, "read-tree", "HEAD", env=temporary_index)
        git(vault, "add", "-A", "--", ".", f":(exclude){KULMINE_FOLDER}/",
            *(f":(exclude,literal){folder}" for folder in excluded_folders(vault)), env=temporary_index)
        tree = git(vault, "write-tree", env=temporary_index).strip()
    head = git(vault, "rev-parse", "HEAD").strip()
    if previous_snapshot and git(vault, "rev-parse", f"{previous_snapshot}^{{tree}}").strip() == tree \
            and git(vault, "merge-base", "--is-ancestor", head, previous_snapshot, check=False) is not None:
        return previous_snapshot
    parents = ["-p", head, *(["-p", previous_snapshot] if previous_snapshot else [])]
    snapshot = git(vault, "commit-tree", tree, *parents, "-m", UNSAVED_SUBJECT).strip()
    git(vault, "update-ref", SNAPSHOT_REF, snapshot)
    return snapshot


def excluded_folders(vault: Path) -> list[str]:
    """The folders and notes the user excluded from kulmine (health records, a diary): no session may read them."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vault as vault_module  # noqa: PLC0415

    return vault_module.excluded(vault)


def checkout_patterns(vault: Path) -> list[str]:
    """The sparse checkout patterns for a worktree of the vault: every file, or the notes and kulmine's settings in a
    clone with only the notes, always without the excluded folders."""
    patterns = ["*.md", f"/{KULMINE_FOLDER}/"] if is_notes_only(vault) else ["/*"]
    for folder in excluded_folders(vault):
        escaped_folder = re.sub(r"([\\*?\[])", r"\\\1", folder)
        patterns += [f"!/{escaped_folder}", f"!/{escaped_folder}/**"]
    return patterns


def hide_excluded_folders(vault: Path, copy: Path) -> None:
    """Keep the excluded folders off the AI copy's disk with a sparse checkout of that worktree alone: their notes stay
    in the branch, so the agent neither reads them nor shows their removal as a change of its own."""
    patterns = checkout_patterns(vault)
    if patterns == ["/*"]:
        if (git(copy, "config", "--worktree", "--get", "core.sparseCheckout", check=False) or "").strip() == "true":
            git(copy, "sparse-checkout", "disable")
        return
    git(copy, "sparse-checkout", "set", "--no-cone", *patterns)


def open_copy(vault: Path) -> dict:
    """The AI copy on the agent's branch, with the user's latest notes brought in, the unsaved ones too
    (`user_snapshot`): a merge where the user's text wins the lines both changed or changed side by side (git
    merges by blocks of adjacent lines), and the user's version of a note
    wins too where git cannot merge on its own (the user deleted a note the agent edited or moved). A merge that still
    fails stops, leaves the branch as it was and names the notes. The agent's commits on GitHub come in first; with
    no network the copy opens with the notes already here."""
    copy = ensure_copy(vault)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(f"the AI copy at {copy} has uncommitted changes: commit them first")
    if is_synced(vault):
        try:
            fetch(vault)
        except Invalid:
            pass
        merge_remote(vault)
    user_branch = vault_branch(vault)
    snapshot = user_snapshot(vault)
    try:
        git(copy, "merge", "-q", "--no-edit", "-X", "theirs", "-m", SYNC_SUBJECT + user_branch, snapshot)
    except Invalid as error:
        conflicting_paths = [path for path in git(copy, "diff", "--name-only", "--diff-filter=U").split("\n") if path]
        try:
            if not conflicting_paths:
                raise
            for path in conflicting_paths:
                user_side = git(copy, "ls-files", "-u", "--", path)
                if any(line.split()[2] == "3" for line in user_side.splitlines()):
                    git(copy, "checkout", "--theirs", "--", path)
                    git(copy, "add", "--", path)
                else:
                    git(copy, "rm", "-q", "--", path)
            git(copy, "commit", "-q", "--no-edit")
        except Invalid:
            subprocess.run([*GIT, "-C", str(copy), "merge", "--abort"], capture_output=True)
            raise Invalid(f"bringing the user's notes into {AI_BRANCH} stopped on "
                          f"{', '.join(conflicting_paths) or error}: run `git -C {copy} merge {snapshot}`, settle those "
                          "notes and commit") from error
    hide_excluded_folders(vault, copy)
    return {"branch": AI_BRANCH, "copy": str(copy)}


def ai_branches(vault: Path) -> list[str]:
    """The agent's branch, once it exists."""
    return [AI_BRANCH] if git(vault, "branch", "--list", AI_BRANCH).strip() else []


def agent_notes(vault: Path) -> set[str]:
    """The notes of the agent's branch whose text differs from the vault's: the ones the agent added or changed. Empty
    without an AI copy."""
    if not is_repository(vault) or not ai_branches(vault):
        return set()
    user_texts = {line.split()[2] for line in git(vault, "ls-tree", "-r", vault_branch(vault)).splitlines()}
    agent_texts = {line.split("\t", 1)[1]: line.split()[2] for line in git(vault, "ls-tree", "-r", AI_BRANCH).splitlines()}
    return {path for path in differing_paths(vault, AI_BRANCH)
            if path.endswith(".md") and path in agent_texts and agent_texts[path] not in user_texts}


def checked_branch(vault: Path, branch: str) -> str:
    """`branch` when it is the agent's branch; raises Invalid otherwise."""
    if branch not in ai_branches(vault):
        raise Invalid(f"{branch} is not the agent's branch")
    return branch


def commits(vault: Path, revision_range: str) -> list[dict]:
    """The commits of `revision_range`, oldest first, with the notes each changes and their number."""
    log = git(vault, "log", "--no-merges", "--no-renames", "--reverse", "--date=iso-strict",
              f"--format=%H{FIELD}%s{FIELD}%ad", "--name-only", revision_range)
    commit_entries: list[dict] = []
    for line in log.splitlines():
        if FIELD in line:
            sha, subject, date = line.split(FIELD)
            commit_entries.append({"commit": sha, "subject": subject, "date": date, "paths": [], "n_of_files": 0})
        elif line.strip() and commit_entries:
            commit_entries[-1]["paths"].append(line)
            commit_entries[-1]["n_of_files"] += 1
    return commit_entries


def differing_paths(vault: Path, branch: str) -> set[str]:
    """The notes whose text differs between the user's folder, unsaved edits included, and the branch: a note the user
    has not committed yet reaches the agent's branch through `user_snapshot`, and is no change of the agent's. It reads
    the branch's own text, since the AI copy's disk hides the excluded folders. git runs once for all the notes: once
    per note, the search on each message takes longer than its hook may."""
    hidden_folders = [KULMINE_FOLDER, *excluded_folders(vault)]
    paths_in_diff = [path for path in git(vault, "diff", "--name-only", "--no-renames", vault_branch(vault),
                                          branch).splitlines()
                     if path and not any(path.startswith(folder + "/") for folder in hidden_folders)]
    branch_texts = {line.split("\t", 1)[1]: line.split()[2]
                    for line in git(vault, "ls-tree", "-r", branch).splitlines()}
    user_files = [path for path in paths_in_diff if (vault / path).is_file()]
    user_texts = dict(zip(user_files, git(vault, "hash-object", "--stdin-paths",
                                          stdin="".join(f"{path}\n" for path in user_files)).splitlines()))
    return {path for path in paths_in_diff if user_texts.get(path) != branch_texts.get(path)}


def pending_commits(vault: Path, branch: str) -> list[dict]:
    """The agent's commits the vault still lacks, oldest first, without the merges that bring in the user's notes: a
    commit copied into the vault gets a new id there, so `git cherry` matches commits by their changes, and a commit
    whose every note now reads the same on both sides (the user's text won it) is no change any more."""
    unmerged_commit_ids = {line[2:] for line in git(vault, "cherry", vault_branch(vault), branch).splitlines()
                           if line.startswith("+ ")}
    still_differing_paths = differing_paths(vault, branch)
    return [entry for entry in commits(vault, f"{vault_branch(vault)}..{branch}")
            if entry["commit"] in unmerged_commit_ids and entry["subject"] != UNSAVED_SUBJECT
            and still_differing_paths & set(entry["paths"])]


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
    """The AI copy and the agent's branch, with the commits the vault lacks, and the latest copied into it."""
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
    """The notes where the branch differs from the vault now, or the notes one of its commits changes, with the lines
    added and removed."""
    checked_branch(vault, branch)
    if commit:
        return commit_files(vault, checked_commit(vault, branch, commit))
    files = []
    still_differing_paths = differing_paths(vault, branch)
    for line in git(vault, "diff", "--numstat", "--no-renames", vault_branch(vault), branch).splitlines():
        added, removed, path = line.split("\t", 2)
        if path not in still_differing_paths:
            continue
        files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                      "removed": int(removed) if removed.isdigit() else 0})
    return sorted(files, key=lambda file: file["path"])


def patch(vault: Path, branch: str, path: str, commit: str = "") -> str:
    """The unified diff of one note from the vault to the branch as they are now, or in one of the branch's
    commits."""
    checked_branch(vault, branch)
    if commit:
        return git(vault, "show", "--format=", checked_commit(vault, branch, commit), "--", path)
    return git(vault, "diff", "--no-renames", vault_branch(vault), branch, "--", path)


def check_user_branch_is_writable(vault: Path) -> None:
    """Raise Invalid in a cloud session: a commit on the user's branch there never reaches GitHub."""
    if is_notes_only(vault):
        raise Invalid("a cloud session only reads your branch of the vault: copy or undo the agent's changes on your "
                      "computer")


def merge(vault: Path, branch: str, chosen_commits: list[str]) -> dict:
    """Copy `chosen_commits` of the agent's branch into the vault, in their order. A conflict with the user's own
    edits stops the copy and leaves the vault as it was. The agent's branch stays: it is the agent's, whole."""
    check_user_branch_is_writable(vault)
    checked_branch(vault, branch)
    if not chosen_commits:
        raise Invalid("name the commits to copy into your vault: the agent's branch is its own and never merges whole")
    pending_commit_ids = [pending_commit["commit"] for pending_commit in pending_commits(vault, branch)]
    for commit in chosen_commits:
        checked_commit(vault, branch, commit)
    head_before = git(vault, "rev-parse", "HEAD").strip()
    subject_by_commit = {pending_commit["commit"]: pending_commit["subject"]
                         for pending_commit in pending_commits(vault, branch)}
    for commit in sorted(chosen_commits, key=pending_commit_ids.index):
        try:
            git(vault, "cherry-pick", "-x", commit)
        except Invalid as error:
            refused = refusal(vault, "cherry-pick", error, f'The change "{subject_by_commit[commit]}"', REDO)
            # The commits picked before this one go too: `--keep` keeps the user's unsaved edits.
            git(vault, "reset", "-q", "--keep", head_before)
            raise refused from error
    return status(vault)


def revert(vault: Path, commit: str) -> dict:
    """Undo an AI change already merged into the vault with a new commit that reverses it."""
    check_user_branch_is_writable(vault)
    if commit not in {entry["commit"] for entry in merges(vault) if not entry["reverted"]}:
        raise Invalid(f"{commit[:7]} is not one of the latest AI changes still in the vault")
    parents = git(vault, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    try:
        git(vault, "revert", "--no-edit", *(["-m", "1"] if len(parents) > 1 else []), commit)
    except Invalid as error:
        raise refusal(vault, "revert", error, "Undoing this change",
                      "Edit those notes back yourself, or ask the agent to.") from error
    return status(vault)
