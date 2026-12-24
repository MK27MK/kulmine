"""The agent's branch of the KB: a git worktree beside the KB where the agent keeps its own version of the notes.

The user's KB is a git repository whose checked-out branch (`main`) only the user writes. The agent owns one
long-lived branch, `ai`, checked out in the AI copy, `<KB>-ai` beside the KB: there it indexes, lints, refactors
and adds notes as it sees fit, one commit per change, and nothing waits for the user. Before each piece of work
`open_copy` brings the user's latest notes into the branch, the user's text winning where both changed a line. The user
compares the two branches in Obsidian, and can copy single commits of the agent into the KB from the Context screen
or `kulmine kb ai`, and undo them. kulmine reads the user's knowledge only from the KB, and the agent's own notes
from the branch.

Once the KB's GitHub repository (`origin`) holds the `ai` branch, `sync` keeps it equal to the local one, so the
agent's notes reach the user's other computers and the cloud sessions (`cloud_kb`), and come back from there.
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
# kulmine's own settings in the KB (excluded folders, lint skips): never a note of the user or of the agent.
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
    """A request the KB's git history cannot satisfy; the message says why, for the user."""


class Refused(Invalid):
    """A merge or undo that git stopped on the user's own edits: a normal outcome, the KB as it was."""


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


def refusal(kb: Path, operation: str, error: Invalid, change: str, conflict_step: str) -> Refused:
    """Undo a merge, cherry-pick or revert that git stopped, so the KB is as it was, and say in the user's terms
    which notes stopped it and the user's next step."""
    conflicting_paths = subprocess.run([*GIT, "-C", str(kb), "diff", "--name-only", "--diff-filter=U"],
                                       capture_output=True, text=True).stdout.split("\n")
    subprocess.run(["git", "-C", str(kb), operation, "--abort"], capture_output=True)
    message = str(error)
    unsaved_paths = re.findall(r"(?m)^\t(.+)$", message)
    if "would be overwritten" in message and unsaved_paths:
        return Refused(f"{change} changes notes you edited after the last commit of your KB "
                       f"({', '.join(unsaved_paths)}): commit them, or wait for Obsidian Git's next backup, then "
                       "try again.")
    named_paths = [path for path in conflicting_paths if path]
    if named_paths:
        return Refused(f"{change} and your own edits change the same lines of {', '.join(named_paths)}, so your "
                       f"KB stays as it was. {conflict_step}")
    return Refused(f"git refused {change}, and your KB is unchanged: {message}")


def is_repository(kb: Path) -> bool:
    """Whether the KB is the top folder of a git repository."""
    try:
        return Path(git(kb, "rev-parse", "--show-toplevel").strip()).resolve() == kb.resolve()
    except (Invalid, OSError):
        return False


def kb_branch(kb: Path) -> str:
    """The branch the KB has checked out: the branch the user writes and merges into."""
    branch = git(kb, "branch", "--show-current").strip()
    if not branch:
        raise Invalid("the KB has no branch checked out: check out its main branch first")
    return branch


def copy_path(kb: Path) -> Path:
    """The AI copy's folder: beside the KB, with the KB's name and `-ai`."""
    return kb.parent / f"{kb.name}{COPY_SUFFIX}"


def is_notes_only(kb: Path) -> bool:
    return (git(kb, "config", "--get", NOTES_ONLY, check=False) or "").strip() == "true"


def commit_id(kb: Path, reference: str) -> str:
    """The commit `reference` points to; "" when there is none."""
    return (git(kb, "rev-parse", "-q", "--verify", reference, check=False) or "").strip()


def ensure_copy(kb: Path) -> Path:
    """The AI copy with the agent's branch checked out, created as a worktree of the KB's repository when it is
    missing; when only GitHub has the branch, it starts from there. A copy left on a branch under the old `ai/` prefix keeps its work: the agent's branch starts from it."""
    if not is_repository(kb):
        raise Invalid(f"{kb} is not a git repository: run `git init` in it and commit the notes first")
    copy = copy_path(kb)
    has_branch = bool(git(kb, "branch", "--list", AI_BRANCH).strip())
    if not (copy / ".git").exists():
        start_point = REMOTE_AI if commit_id(kb, REMOTE_AI) else kb_branch(kb)
        git(kb, "worktree", "add", "-q", "--no-checkout",
            *([str(copy), AI_BRANCH] if has_branch else ["--no-track", "-b", AI_BRANCH, str(copy), start_point]))
        # Before the checkout, so the excluded folders never touch the copy's disk.
        hide_excluded_folders(kb, copy)
        git(copy, "checkout", "-q", AI_BRANCH)
        return copy
    checked_out = git(copy, "branch", "--show-current").strip()
    if checked_out != AI_BRANCH:
        if git(copy, "status", "--porcelain").strip():
            raise Invalid(f"the AI copy at {copy} has uncommitted changes on {checked_out or 'no branch'}: commit "
                          "them first")
        start_point = git(copy, "rev-parse", "HEAD").strip() if checked_out.startswith(OLD_BRANCH_PREFIX) \
            else kb_branch(kb)
        git(copy, "checkout", "-q", "--detach")
        retire_old_branches(kb)
        git(copy, "checkout", "-q", *([AI_BRANCH] if has_branch else ["-b", AI_BRANCH, start_point]))
    return copy


def retire_old_branches(kb: Path) -> None:
    """Rename each branch under the old `ai/` prefix to `ai-old/`: git keeps no branch `ai` beside branches `ai/…`, and
    the renamed ones keep their commits for the user."""
    old_branches = git(kb, "for-each-ref", "--format=%(refname:short)", f"refs/heads/{OLD_BRANCH_PREFIX}").split()
    for old_branch in old_branches:
        git(kb, "branch", "-m", old_branch, RETIRED_BRANCH_PREFIX + old_branch.removeprefix(OLD_BRANCH_PREFIX))


def is_synced(kb: Path) -> bool:
    """Whether the agent's branch goes to GitHub: once GitHub has it, and always from a cloud session, whose computer
    is discarded with the session."""
    return bool(commit_id(kb, REMOTE_AI)) or is_notes_only(kb)


def fetch(kb: Path) -> None:
    """Fetch the KB's branches from GitHub. In a cloud session the user's branch moves forward too: only the user's
    computer writes it."""
    network_git(kb, "fetch", "-q", "origin")
    if is_notes_only(kb):
        network_git(kb, "merge", "-q", "--ff-only", f"refs/remotes/origin/{kb_branch(kb)}")


def merge_remote(kb: Path) -> None:
    """Merge into the agent's branch the commits another computer sent to GitHub; on a line both changed, this
    computer's text stays."""
    if not commit_id(kb, REMOTE_AI) or git(kb, "merge-base", "--is-ancestor", REMOTE_AI, AI_BRANCH,
                                              check=False) is not None:
        return
    copy = ensure_copy(kb)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(f"the AI copy at {copy} has uncommitted changes: commit them first")
    try:
        network_git(copy, "merge", "-q", "--no-edit", "-X", "ours", "-m", REMOTE_SYNC_SUBJECT, REMOTE_AI)
    except Invalid as error:
        subprocess.run([*GIT, "-C", str(copy), "merge", "--abort"], capture_output=True)
        raise Invalid(f"the agent's commits on GitHub and the ones here do not merge on their own: run `git -C {copy} "
                      f"merge {REMOTE_AI}`, settle the notes it names and commit. {error}") from error


def sync(kb: Path, first_push: bool = False) -> None:
    """Make the agent's branch here and on GitHub equal, when it goes there (`is_synced`). `first_push` sends it there
    the first time, and takes in the branch a cloud session may have sent before."""
    if not first_push and not is_synced(kb):
        return
    # Another session can push between the fetch and the push: the second round takes its commits in.
    for is_last_round in (False, True):
        fetch(kb)
        merge_remote(kb)
        if commit_id(kb, REMOTE_AI) == commit_id(kb, AI_BRANCH):
            return
        try:
            network_git(kb, "push", "-q", "origin", f"refs/heads/{AI_BRANCH}:refs/heads/{AI_BRANCH}")
            return
        except Invalid:
            if is_last_round:
                raise


def user_snapshot(kb: Path) -> str:
    """The commit that holds the user's notes as they are on disk, unsaved ones included, built in a temporary index
    so the user's index, branch and files stay as they are. Each one has as parents the KB's branch and the
    snapshot the agent's branch last took in: a merge then brings only what the user changed since that sync, and the
    agent's edits to a note the user left uncommitted survive. The KB's branch when nothing was ever unsaved."""
    # The user never writes in a clone with only the notes, and its missing attachments would read as deleted.
    if is_notes_only(kb):
        return kb_branch(kb)
    previous_snapshot = commit_id(kb, SNAPSHOT_REF)
    if previous_snapshot and git(kb, "merge-base", "--is-ancestor", previous_snapshot, AI_BRANCH, check=False) is None:
        previous_snapshot = ""
    if not previous_snapshot and not git(kb, "status", "--porcelain").strip():
        return kb_branch(kb)
    with tempfile.TemporaryDirectory() as folder:
        temporary_index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(kb, "read-tree", "HEAD", env=temporary_index)
        git(kb, "add", "-A", "--", ".", f":(exclude){KULMINE_FOLDER}/",
            *(f":(exclude,literal){folder}" for folder in excluded_folders(kb)), env=temporary_index)
        tree = git(kb, "write-tree", env=temporary_index).strip()
    head = git(kb, "rev-parse", "HEAD").strip()
    if previous_snapshot and git(kb, "rev-parse", f"{previous_snapshot}^{{tree}}").strip() == tree \
            and git(kb, "merge-base", "--is-ancestor", head, previous_snapshot, check=False) is not None:
        return previous_snapshot
    parents = ["-p", head, *(["-p", previous_snapshot] if previous_snapshot else [])]
    snapshot = git(kb, "commit-tree", tree, *parents, "-m", UNSAVED_SUBJECT).strip()
    git(kb, "update-ref", SNAPSHOT_REF, snapshot)
    return snapshot


def excluded_folders(kb: Path) -> list[str]:
    """The folders and notes the user excluded from kulmine (health records, a diary): no session may read them."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kb as kb_module  # noqa: PLC0415

    return kb_module.excluded(kb)


def checkout_patterns(kb: Path) -> list[str]:
    """The sparse checkout patterns for a worktree of the KB: every file, or the notes and kulmine's settings in a
    clone with only the notes, always without the excluded folders."""
    patterns = ["*.md", f"/{KULMINE_FOLDER}/"] if is_notes_only(kb) else ["/*"]
    for folder in excluded_folders(kb):
        escaped_folder = re.sub(r"([\\*?\[])", r"\\\1", folder)
        patterns += [f"!/{escaped_folder}", f"!/{escaped_folder}/**"]
    return patterns


def hide_excluded_folders(kb: Path, copy: Path) -> None:
    """Keep the excluded folders off the AI copy's disk with a sparse checkout of that worktree alone: their notes stay
    in the branch, so the agent neither reads them nor shows their removal as a change of its own."""
    patterns = checkout_patterns(kb)
    if patterns == ["/*"]:
        if (git(copy, "config", "--worktree", "--get", "core.sparseCheckout", check=False) or "").strip() == "true":
            git(copy, "sparse-checkout", "disable")
        return
    git(copy, "sparse-checkout", "set", "--no-cone", *patterns)


def open_copy(kb: Path) -> dict:
    """The AI copy on the agent's branch, with the user's latest notes brought in, the unsaved ones too
    (`user_snapshot`): a merge where the user's text wins the lines both changed or changed side by side (git
    merges by blocks of adjacent lines), and the user's version of a note
    wins too where git cannot merge on its own (the user deleted a note the agent edited or moved). A merge that still
    fails stops, leaves the branch as it was and names the notes. The agent's commits on GitHub come in first; with
    no network the copy opens with the notes already here."""
    copy = ensure_copy(kb)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(f"the AI copy at {copy} has uncommitted changes: commit them first")
    if is_synced(kb):
        try:
            fetch(kb)
        except Invalid:
            pass
        merge_remote(kb)
    user_branch = kb_branch(kb)
    snapshot = user_snapshot(kb)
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
    hide_excluded_folders(kb, copy)
    return {"branch": AI_BRANCH, "copy": str(copy)}


def ai_branches(kb: Path) -> list[str]:
    """The agent's branch, once it exists."""
    return [AI_BRANCH] if git(kb, "branch", "--list", AI_BRANCH).strip() else []


def agent_notes(kb: Path) -> set[str]:
    """The notes of the agent's branch whose text differs from the KB's: the ones the agent added or changed. Empty
    without an AI copy."""
    if not is_repository(kb) or not ai_branches(kb):
        return set()
    user_texts = {line.split()[2] for line in git(kb, "ls-tree", "-r", kb_branch(kb)).splitlines()}
    agent_texts = {line.split("\t", 1)[1]: line.split()[2] for line in git(kb, "ls-tree", "-r", AI_BRANCH).splitlines()}
    return {path for path in differing_paths(kb, AI_BRANCH)
            if path.endswith(".md") and path in agent_texts and agent_texts[path] not in user_texts}


def checked_branch(kb: Path, branch: str) -> str:
    """`branch` when it is the agent's branch; raises Invalid otherwise."""
    if branch not in ai_branches(kb):
        raise Invalid(f"{branch} is not the agent's branch")
    return branch


def commits(kb: Path, revision_range: str) -> list[dict]:
    """The commits of `revision_range`, oldest first, with the notes each changes and their number."""
    log = git(kb, "log", "--no-merges", "--no-renames", "--reverse", "--date=iso-strict",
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


def differing_paths(kb: Path, branch: str) -> set[str]:
    """The notes whose text differs between the user's folder, unsaved edits included, and the branch: a note the user
    has not committed yet reaches the agent's branch through `user_snapshot`, and is no change of the agent's. It reads
    the branch's own text, since the AI copy's disk hides the excluded folders. git runs once for all the notes: once
    per note, the search on each message takes longer than its hook may."""
    hidden_folders = [KULMINE_FOLDER, *excluded_folders(kb)]
    paths_in_diff = [path for path in git(kb, "diff", "--name-only", "--no-renames", kb_branch(kb),
                                          branch).splitlines()
                     if path and not any(path.startswith(folder + "/") for folder in hidden_folders)]
    branch_texts = {line.split("\t", 1)[1]: line.split()[2]
                    for line in git(kb, "ls-tree", "-r", branch).splitlines()}
    user_files = [path for path in paths_in_diff if (kb / path).is_file()]
    user_texts = dict(zip(user_files, git(kb, "hash-object", "--stdin-paths",
                                          stdin="".join(f"{path}\n" for path in user_files)).splitlines()))
    return {path for path in paths_in_diff if user_texts.get(path) != branch_texts.get(path)}


def pending_commits(kb: Path, branch: str) -> list[dict]:
    """The agent's commits the KB still lacks, oldest first, without the merges that bring in the user's notes: a
    commit copied into the KB gets a new id there, so `git cherry` matches commits by their changes, and a commit
    whose every note now reads the same on both sides (the user's text won it) is no change any more."""
    unmerged_commit_ids = {line[2:] for line in git(kb, "cherry", kb_branch(kb), branch).splitlines()
                           if line.startswith("+ ")}
    still_differing_paths = differing_paths(kb, branch)
    return [entry for entry in commits(kb, f"{kb_branch(kb)}..{branch}")
            if entry["commit"] in unmerged_commit_ids and entry["subject"] != UNSAVED_SUBJECT
            and still_differing_paths & set(entry["paths"])]


def merges(kb: Path) -> list[dict]:
    """The latest AI changes merged into the KB, newest first: whole branches and single commits."""
    log = git(kb, "log", kb_branch(kb), "-n", "400", "--date=iso-strict",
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


def status(kb: Path) -> dict:
    """The AI copy and the agent's branch, with the commits the KB lacks, and the latest copied into it."""
    if not is_repository(kb):
        return {"repository": False, "copy": None, "branches": [], "merges": []}
    branch = kb_branch(kb)
    copy = copy_path(kb)
    has_copy = (copy / ".git").exists()
    checked_out = git(copy, "branch", "--show-current").strip() if has_copy else ""
    branches = []
    for name in ai_branches(kb):
        branches.append({"branch": name, "commits": pending_commits(kb, name),
                         "n_of_files": len(changed_files(kb, name)), "checked_out": name == checked_out})
    return {"repository": True, "kb_branch": branch, "copy": str(copy) if has_copy else None,
            "branches": branches, "merges": merges(kb)}


def checked_commit(kb: Path, branch: str, commit: str) -> str:
    """`commit` when the branch has it and the KB lacks it; raises Invalid otherwise."""
    if commit not in {entry["commit"] for entry in pending_commits(kb, branch)}:
        raise Invalid(f"{commit[:7]} is not a commit of {branch} still to merge")
    return commit


def commit_files(kb: Path, commit: str) -> list[dict]:
    """The notes one commit changes, with the lines added and removed in each."""
    files = []
    for line in git(kb, "show", "--numstat", "--format=", commit).splitlines():
        added, removed, path = line.split("\t", 2)
        files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                      "removed": int(removed) if removed.isdigit() else 0})
    return files


def changed_files(kb: Path, branch: str, commit: str = "") -> list[dict]:
    """The notes where the branch differs from the KB now, or the notes one of its commits changes, with the lines
    added and removed."""
    checked_branch(kb, branch)
    if commit:
        return commit_files(kb, checked_commit(kb, branch, commit))
    files = []
    still_differing_paths = differing_paths(kb, branch)
    for line in git(kb, "diff", "--numstat", "--no-renames", kb_branch(kb), branch).splitlines():
        added, removed, path = line.split("\t", 2)
        if path not in still_differing_paths:
            continue
        files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                      "removed": int(removed) if removed.isdigit() else 0})
    return sorted(files, key=lambda file: file["path"])


def patch(kb: Path, branch: str, path: str, commit: str = "") -> str:
    """The unified diff of one note from the KB to the branch as they are now, or in one of the branch's
    commits."""
    checked_branch(kb, branch)
    if commit:
        return git(kb, "show", "--format=", checked_commit(kb, branch, commit), "--", path)
    return git(kb, "diff", "--no-renames", kb_branch(kb), branch, "--", path)


def check_user_branch_is_writable(kb: Path) -> None:
    """Raise Invalid in a cloud session: a commit on the user's branch there never reaches GitHub."""
    if is_notes_only(kb):
        raise Invalid("a cloud session only reads your branch of the KB: copy or undo the agent's changes on your "
                      "computer")


def merge(kb: Path, branch: str, chosen_commits: list[str]) -> dict:
    """Copy `chosen_commits` of the agent's branch into the KB, in their order. A conflict with the user's own
    edits stops the copy and leaves the KB as it was. The agent's branch stays: it is the agent's, whole."""
    check_user_branch_is_writable(kb)
    checked_branch(kb, branch)
    if not chosen_commits:
        raise Invalid("name the commits to copy into your KB: the agent's branch is its own and never merges whole")
    pending_commit_ids = [pending_commit["commit"] for pending_commit in pending_commits(kb, branch)]
    for commit in chosen_commits:
        checked_commit(kb, branch, commit)
    head_before = git(kb, "rev-parse", "HEAD").strip()
    subject_by_commit = {pending_commit["commit"]: pending_commit["subject"]
                         for pending_commit in pending_commits(kb, branch)}
    for commit in sorted(chosen_commits, key=pending_commit_ids.index):
        try:
            git(kb, "cherry-pick", "-x", commit)
        except Invalid as error:
            refused = refusal(kb, "cherry-pick", error, f'The change "{subject_by_commit[commit]}"', REDO)
            # The commits picked before this one go too: `--keep` keeps the user's unsaved edits.
            git(kb, "reset", "-q", "--keep", head_before)
            raise refused from error
    return status(kb)


def revert(kb: Path, commit: str) -> dict:
    """Undo an AI change already merged into the KB with a new commit that reverses it."""
    check_user_branch_is_writable(kb)
    if commit not in {entry["commit"] for entry in merges(kb) if not entry["reverted"]}:
        raise Invalid(f"{commit[:7]} is not one of the latest AI changes still in the KB")
    parents = git(kb, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    try:
        git(kb, "revert", "--no-edit", *(["-m", "1"] if len(parents) > 1 else []), commit)
    except Invalid as error:
        raise refusal(kb, "revert", error, "Undoing this change",
                      "Edit those notes back yourself, or ask the agent to.") from error
    return status(kb)
