"""The agent's branch of the KB: a git worktree beside the KB where the agent keeps its own version of the notes.

The user's KB is a git repository whose checked-out branch (`main`) only the user writes. The agent owns one
long-lived branch, `ai`, checked out in the AI copy, `<KB>-ai` beside the KB: there it indexes, lints, refactors
and adds notes as it sees fit, one commit per change, and nothing waits for the user. Before each piece of work
`open_copy` brings the user's latest notes into the branch, note by note (`kb_merge`), the user's text winning where
both changed a line. The user compares the two versions on the KB screen, and copies there the parts of the agent's
they want (`kb_sides`). kulmine reads the user's knowledge only from the KB, and the agent's own notes from the branch.

Once the KB's GitHub repository (`origin`) holds the `ai` branch, `sync` keeps it equal to the local one, so the
agent's notes reach the user's other computers and the cloud sessions (`cloud_kb`), and come back from there.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb_merge  # noqa: E402
import kb_version  # noqa: E402
import note_text  # noqa: E402

AI_BRANCH = "ai"
# The prefix of the branches the agent opened per piece of work before it kept one branch: the first `open_copy` keeps the
# work of the branch the copy has checked out.
OLD_BRANCH_PREFIX = "ai/"
RETIRED_BRANCH_PREFIX = "ai-old/"
SYNC_SUBJECT = "Bring in the user's notes from "
UNSAVED_SUBJECT = "User's notes not yet committed"
IDS_SUBJECT = "Give the new notes their id"
LINKS_SUBJECT = "Repair the links to the renamed notes"
REWOUND_SUBJECT = "The user undid changes they had taken from the agent"
# The last snapshot of the user's notes merged into the agent's branch: a ref outside the branches, which no one checks
# out.
SNAPSHOT_REF = "refs/kulmine/user-snapshot"
# kulmine's own settings in the KB (excluded folders, lint skips): never a note of the user or of the agent.
KULMINE_FOLDER = ".kulmine"
COPY_SUFFIX = "-ai"
# The agent's branch as GitHub last showed it.
REMOTE_AI = f"refs/remotes/origin/{AI_BRANCH}"
REMOTE_SYNC_SUBJECT = "Bring in the agent's commits from GitHub"
NETWORK_TIMEOUT = 45
# The git setting that marks a clone made for a cloud session: only the notes are on its disk, and the user never
# writes there.
NOTES_ONLY = "kulmine.notesOnly"
NO_REPOSITORY = "The KB is not a git repository. The user turns on the backup in KB settings (`kulmine open 'kb#settings' --open`)."
UNCOMMITTED_CHANGES = "AI KB has uncommitted changes in {copy}. Commit them first."

class Invalid(Exception):
    """A request the KB's git history cannot satisfy; the message says why, for the user."""


# Without it git writes a path with an accent ("attività") as escaped octal bytes in quotes.
GIT = ["git", "-c", "core.quotepath=false"]


def failure(command: str, message: str) -> str:
    """The error of a failed git command for the user: of git's own message, often long, only the line with the cause."""
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    cause = next((line for line in lines if line.startswith(("fatal: ", "error: "))), lines[-1] if lines else "")
    cause = cause.removeprefix("fatal: ").removeprefix("error: ").rstrip(".:")
    return f"git {command} failed: {cause}." if cause else f"git {command} failed."


def git(repository: Path, *arguments: str, env: dict[str, str] | None = None, check: bool = True,
        stdin: str | None = None) -> str | None:
    """The standard output of `git` run in `repository`; raises Invalid with the cause when it fails, or with `check` off
    returns None."""
    completed = subprocess.run([*GIT, "-C", str(repository), *arguments], capture_output=True, text=True, input=stdin,
                               env={**os.environ, **env} if env else None)
    if not check:
        return completed.stdout if completed.returncode == 0 else None
    if completed.returncode != 0:
        raise Invalid(failure(arguments[0], completed.stderr or completed.stdout))
    return completed.stdout


def network_git(repository: Path, *arguments: str) -> str:
    """`git` for a command that reaches GitHub: it fails instead of asking for a password or waiting without end."""
    try:
        completed = subprocess.run([*GIT, "-C", str(repository), *arguments], capture_output=True, text=True,
                                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=NETWORK_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Invalid(f"git {arguments[0]} got no answer in {NETWORK_TIMEOUT} seconds. Check the connection.") from None
    if completed.returncode != 0:
        raise Invalid(failure(arguments[0], completed.stderr or completed.stdout))
    return completed.stdout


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
        raise Invalid("The KB has no branch checked out. Check out its main branch.")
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
    missing; when only GitHub has the branch, it starts from there. A copy left on a branch under the old `ai/` prefix
    keeps its work: the agent's branch starts from it."""
    if not is_repository(kb):
        raise Invalid(NO_REPOSITORY)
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
            raise Invalid(UNCOMMITTED_CHANGES.format(copy=copy))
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
        raise Invalid(UNCOMMITTED_CHANGES.format(copy=copy))
    try:
        network_git(copy, "merge", "-q", "--no-edit", "-X", "ours", "-m", REMOTE_SYNC_SUBJECT, REMOTE_AI)
    except Invalid as error:
        subprocess.run([*GIT, "-C", str(copy), "merge", "--abort"], capture_output=True)
        raise Invalid(f"The agent's commits here and on GitHub conflict. Run git -C {shlex.quote(str(copy))} merge "
                      f"{REMOTE_AI}, resolve the conflicts and commit.") from error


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
        # From a copy of the user's index git knows the files unchanged since, and reads the others alone.
        index = kb / git(kb, "rev-parse", "--git-path", "index").strip()
        if index.is_file():
            shutil.copyfile(index, temporary_index["GIT_INDEX_FILE"])
        git(kb, "read-tree", "-m", "HEAD", env=temporary_index)
        shared_files = ["--", ".", f":(exclude){KULMINE_FOLDER}/",
                        *(f":(exclude,literal){folder}" for folder in excluded_folders(kb))]
        git(kb, "add", "-u", *shared_files, env=temporary_index)
        # For new files `git add` fails on an excluded folder that `.gitignore` lists too, while `git ls-files` accepts it
        # and leaves the ignored files out; `--force` then skips the same check on the files it lists. Without `-z` git
        # quotes a name with a line break, and reads it back the same way.
        new_files = git(kb, "ls-files", "--others", "--exclude-standard", *shared_files, env=temporary_index)
        if new_files:
            git(kb, "add", "--force", "--pathspec-from-file=-", stdin=new_files,
                env={**temporary_index, "GIT_LITERAL_PATHSPECS": "1"})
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
    return kb_version.kb.excluded(kb)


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
    (`user_snapshot`). The agent's commits on GitHub come in first; with no network the copy opens with the notes
    already here."""
    copy = ensure_copy(kb)
    if git(copy, "status", "--porcelain").strip():
        raise Invalid(UNCOMMITTED_CHANGES.format(copy=copy))
    if is_synced(kb):
        try:
            fetch(kb)
        except Invalid:
            pass
        merge_remote(kb)
    bring_in(kb, copy, user_snapshot(kb))
    hide_excluded_folders(kb, copy)
    return {"branch": AI_BRANCH, "copy": str(copy)}


def committed_version(kb: Path, commit: str) -> kb_version.Version:
    """The KB as `commit` holds it, with the user's private folders closed."""
    return kb_version.git_version(kb, commit, excluded_folders(kb), kb_version.kb.attachment_folder(kb))


def bring_in(kb: Path, copy: Path, snapshot: str) -> None:
    """Merge `snapshot`, the user's notes, into the agent's branch, and give the notes without an id theirs once the
    user's have one (`kulmine kb ids`)."""
    is_merged = git(kb, "merge-base", "--is-ancestor", snapshot, AI_BRANCH, check=False) is not None
    shared_commit = commit_id(kb, snapshot) if is_merged else \
        (git(kb, "merge-base", AI_BRANCH, snapshot, check=False) or "").split("\n")[0]
    if is_notes_only(kb):
        # The clone fetches a missing note alone when a command asks for it, and all of them at once for a diff.
        for commit in {shared_commit, snapshot} - {""}:
            git(kb, "diff", "--numstat", commit, AI_BRANCH, "--", "*.md", "*.html", check=False)
    user, agent = committed_version(kb, snapshot), committed_version(kb, AI_BRANCH)
    has_ids = any(note_text.OWN_ID.fullmatch(note_id) for note_id in user.ids.values())
    if is_merged and not (has_ids and set(agent.notes) - agent.ids.keys()):
        return
    # Two unrelated histories share no version: every file is new on both sides.
    shared = committed_version(kb, shared_commit) if shared_commit else kb_version.Version({}, lambda _: {})
    merged_version = kb_merge.merged(shared, user, agent)
    if has_ids:
        kb_merge.with_ids(merged_version, user, agent)
    parents = [AI_BRANCH] if is_merged else [AI_BRANCH, snapshot]
    subject = IDS_SUBJECT if is_merged else SYNC_SUBJECT + kb_branch(kb)
    commit = git(kb, "commit-tree", write_tree(kb, merged_version),
                 *(word for parent in parents for word in ("-p", parent)), "-m", subject).strip()
    git(copy, "merge", "-q", "--ff-only", commit)


def rewind_shared_version(kb: Path, copy: Path, shared_commit: str, earlier_commit: str, paths: list[str]) -> None:
    """Take the files and folders at `paths` back to `earlier_commit` in `shared_commit`, the last version both sides
    shared, and leave the agent's notes as they are. The user undid changes they had taken from the agent: the next sync
    would read that undo as an edit of the user's and take the same changes out of the agent's branch."""
    shared_version, earlier_version = committed_version(kb, shared_commit), committed_version(kb, earlier_commit)

    def is_rewound(file: str) -> bool:
        return any(kb_version.is_under(file, path) for path in paths)

    rewound_version = kb_merge.Merged()
    rewound_version.files = {**{path: file for path, file in shared_version.files.items() if not is_rewound(path)},
                             **{path: file for path, file in earlier_version.files.items() if is_rewound(path)}}
    snapshot = git(kb, "commit-tree", write_tree(kb, rewound_version), "-p", shared_commit, "-m", REWOUND_SUBJECT).strip()
    commit = git(kb, "commit-tree", f"{AI_BRANCH}^{{tree}}", "-p", AI_BRANCH, "-p", snapshot, "-m", REWOUND_SUBJECT).strip()
    git(copy, "merge", "-q", "--ff-only", commit)
    git(kb, "update-ref", SNAPSHOT_REF, snapshot)


def commit_version(kb: Path, copy: Path, next_version: kb_merge.Merged, subject: str) -> str:
    """Commit the agent's next version on its branch, and bring the AI copy to it. Returns the commit."""
    commit = git(kb, "commit-tree", write_tree(kb, next_version), "-p", AI_BRANCH, "-m", subject).strip()
    git(copy, "merge", "-q", "--ff-only", commit)
    return commit


def repair_links(kb: Path, copy: Path, user: kb_version.Version, agent_path_by_user: dict[str, str],
                 left_paths: set[str]) -> None:
    """Lead each broken link of the agent's notes to the note it still reaches in the user's KB: the agent can rename a note and
    leave its own links with the old name. The notes at `left_paths` stay as they are: the user ignored their differences, and
    a new text would show them again."""
    user_path_by_agent = {agent_path: path for path, agent_path in agent_path_by_user.items()}
    if all(path == agent_path for path, agent_path in agent_path_by_user.items()):
        return
    agent = committed_version(kb, AI_BRANCH)
    next_version = kb_merge.Merged()
    next_version.files = dict(agent.files)
    for path in set(agent.notes) - left_paths:
        def renamed(written: str, linking_path: str = path) -> str | None:
            if agent.reached(written, linking_path):
                return None
            user_path = user.reached(written, user_path_by_agent.get(linking_path, linking_path))
            agent_path = agent_path_by_user.get(user_path or "")
            return agent.link_to(agent_path, linking_path, written) if agent_path else None

        if (repaired_text := note_text.rewritten_links(agent.text(path), renamed)) != agent.text(path):
            next_version.text_by_path[path] = repaired_text
    if next_version.text_by_path:
        commit_version(kb, copy, next_version, LINKS_SUBJECT)


def write_tree(repository: Path, merged_version: kb_merge.Merged) -> str:
    """The git tree of the merged version, built apart from every checkout and index."""
    blob_by_path = {path: file.blob for path, file in merged_version.files.items()}
    with tempfile.TemporaryDirectory() as folder:
        for number, text in enumerate(merged_version.text_by_path.values()):
            (Path(folder) / str(number)).write_bytes(text.encode("utf-8", errors="surrogateescape"))
        written_files = "".join(f"{Path(folder) / str(number)}\n" for number in range(len(merged_version.text_by_path)))
        blobs = git(repository, "hash-object", "-w", "--no-filters", "--stdin-paths", stdin=written_files).split()
        blob_by_path.update(zip(merged_version.text_by_path, blobs))
        index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        entries = "".join(f"{merged_version.files[path].mode} {blob}\t{path}\0" for path, blob in blob_by_path.items())
        git(repository, "update-index", "-z", "--index-info", env=index, stdin=entries)
        # A clone with only the notes lacks the attachments: the tree names them all the same.
        return git(repository, "write-tree", "--missing-ok", env=index).strip()


def ai_branches(kb: Path) -> list[str]:
    """The agent's branch, once it exists."""
    return [AI_BRANCH] if git(kb, "branch", "--list", AI_BRANCH).strip() else []


def agent_notes(kb: Path) -> set[str]:
    """The notes of the agent's branch that hold words of its own: a line that no note of the KB has. A note the agent moved,
    relinked or joined from the user's holds none. Empty without an AI copy."""
    if not is_repository(kb) or not ai_branches(kb):
        return set()
    user_texts, agent_texts = ({line.split("\t", 1)[1]: line.split()[2] for line in git(kb, "ls-tree", "-r", branch).splitlines()}
                               for branch in (kb_branch(kb), AI_BRANCH))
    differing_notes = {path for path in differing_paths(kb, AI_BRANCH) if path.endswith(".md")}
    unmoved_texts = set(user_texts.values())
    changed_notes = {path for path in differing_notes & agent_texts.keys() if agent_texts[path] not in unmoved_texts}
    if not changed_notes:
        return set()

    def read_lines(blobs: set[str]) -> dict[str, set[str]]:
        """The lines of each note's body as a reader sees them, without the headings: joining two notes adds headings and
        moves the old ones down a level."""
        lines_by_blob = {}
        for blob, content in kb_version.read_blobs(kb, blobs).items():
            _, body = note_text.split_fields(content.decode("utf-8", errors="replace"))
            lines = (note_text.without_links(line) for line in body.splitlines())
            lines_by_blob[blob] = {line for line in lines if line and not line.startswith("#")}
        return lines_by_blob

    # The notes the agent moved, relinked or joined come from the user's notes that differ from the branch.
    user_lines = set().union(*read_lines({user_texts[path] for path in differing_notes & user_texts.keys()}).values())
    lines_by_blob = read_lines({agent_texts[path] for path in changed_notes})
    return {path for path in changed_notes if not lines_by_blob[agent_texts[path]] <= user_lines}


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
