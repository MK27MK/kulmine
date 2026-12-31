#!/usr/bin/env python3
"""The user's records: the approvals of a project's texts, the comments, the disabled parts, the corrections of the agent and
the replies on pages, kept in the user's knowledge base (KB).

A project may be public and its records are the user's own, so they are in the KB's git repository, on the branch `kulmine`.
That branch shares no commit and no file with the user's notes, and no folder has it checked out: its files are in
`<the KB's git folder>/kulmine/records`, where the app reads and writes them. `LOCK` groups the writes of one change, and
its end commits them and sends them to the KB's GitHub repository (`origin`) in the background. Another computer and a cloud
session (`cloud_kb.py`) get them from there, and `merged` joins the changes of both sides part by part.

    projects/<key>/approvals.json, disabled.json        the reviews of a project (`approvals.py`, `disabled.py`)
    projects/<key>/pages/<address of the page>.json     the user's replies, comments and marks (`page_data.py`)
    corrections.json, session-comments.json             `corrections.py`, `session_comments.py`
    notes/comments.json, notes/pages/<id>.json          the comments on the notes, the pages kept in the KB
    screens/<name>.json                                 the comments on the app's screens

The key of a project is the address of its `origin`, such as `github.com/ada/shop`: every computer, clone and worktree has
the same. Without a KB under git the records stay in the project and in the app's own folder, and move into the KB the first
time a program asks for them with one connected. `{"reviews": "project"}` in `.kulmine/config.json` keeps the reviews in the
project's repository, for a team.

    records.py [path] [--root DIR]   print the folder with the records of the project around DIR
    records.py sync                  commit the latest records, and bring them level with the ones on GitHub

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "hooks")]
import kb as kb_module  # noqa: E402
import repository  # noqa: E402
import settings  # noqa: E402

try:
    import fcntl
except ImportError:  # Windows has no file locks of this kind: there two programs may save at once.
    fcntl = None  # type: ignore[assignment]

BRANCH = "refs/heads/kulmine"
REMOTE_BRANCH = "refs/remotes/origin/kulmine"
README = "README.md"
README_TITLE = "# kulmine records"
README_TEXT = f"""{README_TITLE}

[kulmine](https://github.com/MK27MK/kulmine) keeps here your approvals, comments, disabled parts, corrections and replies on
pages. It writes this branch by itself: change the records in the app.
"""
COMMIT_SUBJECT = "Keep the latest reviews, comments and corrections"
MERGE_SUBJECT = "Bring in the records of another computer"
# The author of the commits, on every computer: git needs one even where the user never set theirs.
AUTHOR = {f"GIT_{role}_{part}": text for role in ("AUTHOR", "COMMITTER")
          for part, text in (("NAME", "kulmine"), ("EMAIL", "kulmine@localhost"))}
REVIEWS = ("approvals.json", "disabled.json")
# The versions of a project's review files that are already in the KB, by the name of the file.
TAKEN_IN = "taken-in.json"
# In the folder of a key the project had before its repository changed address: the key it has now.
NEW_KEY = "new-key.json"
# The app's own list of the projects of this computer, with the key of each and the `origin` it comes from.
KEYS = "record-keys.json"
# In the app's own folder, the files of before their move into the KB.
KEPT_ORIGINALS = "moved-to-kb"
WITHOUT_COMMITS = "local/folder-"
PORTABLE = re.compile(r"@(kb|ai-kb|project):([^:]*):(.*)", re.S)
SECONDS_BETWEEN_SYNCS = 120
SECONDS_TO_GATHER_CHANGES = 1
N_OF_PUSH_ATTEMPTS = 3
MISSING = object()

NOT_PRIVATE = ("The KB's repository on GitHub is public, so your reviews and comments stay on this computer. Make it private, "
               "then run `kulmine records sync`.")
UNKNOWN_VISIBILITY = ("GitHub didn't say whether the KB's repository is private, so your reviews and comments stay on this computer "
                      "for now. For a private repository on another host, run `git -C {kb} config remote.origin.kulmine-public false`.")
OTHER_BRANCH = "The KB's repository has a branch `kulmine` with other files. Rename it, and kulmine keeps its records there."


# ---------------------------------------------------------------------------------------------------------------------
# Writes.

class Lock:
    """One writer at a time among the threads and the programs of this computer. The end of the outermost block commits the
    records written in it and sends them to GitHub in the background."""

    def __init__(self) -> None:
        self._thread_lock = threading.RLock()
        self._depth = 0
        self._file = None
        self._kbs_to_commit: set[Path] = set()

    def __enter__(self) -> None:
        self._thread_lock.acquire()
        self._depth += 1
        if self._depth == 1 and fcntl:
            try:
                self._file = app_file("records.lock").open("w")
                fcntl.flock(self._file, fcntl.LOCK_EX)
            except OSError:
                # A sandbox closes the app's folder: the records of a project without a KB can still change.
                self._file = None

    def __exit__(self, *_: object) -> None:
        written_kbs: set[Path] = set()
        try:
            if self._depth == 1:
                written_kbs, self._kbs_to_commit = self._kbs_to_commit, set()
                for kb in written_kbs:
                    save_errors(kb, commit)
        finally:
            self._depth -= 1
            if self._depth == 0 and self._file:
                self._file.close()
                self._file = None
            self._thread_lock.release()
        for kb in written_kbs:
            start_sync(kb)

    def note(self, kb: Path) -> None:
        self._kbs_to_commit.add(kb)

    def forget(self, kb: Path) -> None:
        self._kbs_to_commit.discard(kb)


LOCK = Lock()


def app_file(name: str) -> Path:
    """A file of the app's own folder, which exists afterwards."""
    import page_data  # noqa: PLC0415

    page_data.HOME.mkdir(parents=True, exist_ok=True)
    return page_data.HOME / name


def text_of(document: object) -> str:
    return document if isinstance(document, str) else json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def read(file: Path) -> dict:
    """The document in a file; {} when it is missing or broken."""
    try:
        document = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def write(file: Path, text: str) -> None:
    """Write a file in one step, since another program may read it at any moment. A file of the KB's records is committed at
    the end of the block that holds `LOCK`."""
    with LOCK:
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.")
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as new_file:
            new_file.write(text)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(temporary, file.stat().st_mode & 0o777 if file.exists() else 0o666 & ~umask)
        os.replace(temporary, file)
        kb = kb_module.connected()
        if kb and (kb / ".git").exists() and file.is_relative_to(folder_in(kb)):
            LOCK.note(kb)


def merged(base: object, ours: object, theirs: object) -> object:
    """The join of two versions of a document that both come from `base`: each part takes the side that changed it, and ours
    where both did. A part one side deleted and the other changed stays. The entries of a list go by their `id`."""
    if ours == theirs or theirs == base:
        return ours
    if ours == base or ours is MISSING:
        return theirs
    if theirs is MISSING:
        return ours
    if isinstance(ours, dict) and isinstance(theirs, dict):
        base_parts = base if isinstance(base, dict) else {}
        parts = {key: merged(base_parts.get(key, MISSING), ours.get(key, MISSING), theirs.get(key, MISSING))
                 for key in dict.fromkeys([*ours, *theirs])}
        return {key: part for key, part in parts.items() if part is not MISSING}
    if isinstance(ours, list) and isinstance(theirs, list):
        if all(isinstance(entry, dict) and "id" in entry for entry in [*ours, *theirs]):
            by_id = [{entry["id"]: entry for entry in entries} for entries in (base if isinstance(base, list) else [], ours, theirs)]
            entries = list(merged(*by_id).values())
            return sorted(entries, key=lambda entry: entry["at"]) if all(entry.get("at") for entry in entries) else entries
        if all(isinstance(entry, str) for entry in [*ours, *theirs]):
            return list(dict.fromkeys([*ours, *theirs]))
    return ours


# ---------------------------------------------------------------------------------------------------------------------
# The folder of the records.

@lru_cache(maxsize=None)
def is_temporary(folder: str) -> bool:
    """Whether the folder is a throwaway one of this computer."""
    path = Path(folder).resolve()
    return any(path.is_relative_to(Path(temporary).resolve()) for temporary in (tempfile.gettempdir(), "/tmp"))


def folder_in(kb: Path) -> Path:
    return repository.common_folder(kb) / "kulmine" / "records"


def folder(kb: Path | None = None) -> Path | None:
    """The folder with the records of the KB, by default the connected one; None without a KB under git. A test keeps to itself:
    a KB in a temporary folder gets no record of a user, and the user's KB none of a throwaway folder."""
    import page_data  # noqa: PLC0415

    kb = kb or kb_module.connected()
    if kb is None or not (kb / ".git").exists() or is_temporary(str(kb)) != is_temporary(str(page_data.HOME)):
        return None
    records_folder = folder_in(kb)
    if not records_folder.is_dir():
        try:
            open_folder(kb)
        except (OSError, git_error()) as error:
            keep_sync_state(kb, str(error))
            return None
    return records_folder


def open_folder(kb: Path) -> None:
    """Make the folder of the records from their branch, the one of GitHub on a computer that never had it, or empty."""
    import ai_copy  # noqa: PLC0415

    records_folder = folder_in(kb)
    with LOCK:
        if records_folder.is_dir():
            return
        branch_commit = ai_copy.commit_id(kb, BRANCH) or ai_copy.commit_id(kb, REMOTE_BRANCH)
        documents = documents_at(kb, branch_commit) if branch_commit else {README: README_TEXT}
        records_folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=records_folder.parent) as temporary:
            new_folder = Path(temporary) / "records"
            new_folder.mkdir()
            for path, document in documents.items():
                (new_folder / path).parent.mkdir(parents=True, exist_ok=True)
                (new_folder / path).write_text(text_of(document), encoding="utf-8")
            if branch_commit:
                ai_copy.git(kb, "update-ref", BRANCH, branch_commit)
            new_folder.rename(records_folder)
        commit(kb)


def git_error() -> type[Exception]:
    import ai_copy  # noqa: PLC0415

    return ai_copy.Invalid


def documents_at(kb: Path, commit_id: str) -> dict[str, object]:
    """Every file of a commit of the records, by its path."""
    import ai_copy  # noqa: PLC0415
    import kb_version  # noqa: PLC0415

    if not commit_id:
        return {}
    if ai_copy.is_notes_only(kb):
        # Such a clone downloads a missing file when a command asks for it, and all of them at once for a diff.
        empty_tree = ai_copy.git(kb, "hash-object", "-t", "tree", "--stdin", stdin="").strip()
        ai_copy.git(kb, "diff", "--numstat", empty_tree, commit_id, check=False)
    blob_by_path = {}
    for entry in filter(None, ai_copy.git(kb, "ls-tree", "-r", "-z", commit_id).split("\0")):
        description, _, path = entry.partition("\t")
        blob_by_path[path] = description.split()[2]
    content_by_blob = kb_version.read_blobs(kb, set(blob_by_path.values()))
    if not content_by_blob.get(blob_by_path.get(README, ""), b"").startswith(README_TITLE.encode()):
        raise ai_copy.Invalid(OTHER_BRANCH)
    documents: dict[str, object] = {}
    for path, blob in blob_by_path.items():
        text = content_by_blob[blob].decode("utf-8", errors="replace")
        try:
            documents[path] = json.loads(text) if path.endswith(".json") else text
        except ValueError:
            documents[path] = text
    return documents


def documents_in(records_folder: Path) -> dict[str, object]:
    """The JSON documents of a records folder, by their path."""
    return {file.relative_to(records_folder).as_posix(): read(file) for file in sorted(records_folder.rglob("*.json"))}


# ---------------------------------------------------------------------------------------------------------------------
# The branch, here and on GitHub.

def commit(kb: Path) -> None:
    """Commit the records as they are on disk, when they differ from the last commit."""
    import ai_copy  # noqa: PLC0415

    with LOCK:
        branch_commit = ai_copy.commit_id(kb, BRANCH)
        tree = tree_of_folder(kb)
        if branch_commit and ai_copy.commit_id(kb, f"{branch_commit}^{{tree}}") == tree:
            return
        move_branch(kb, tree, [branch_commit] if branch_commit else [], COMMIT_SUBJECT)


def tree_of_folder(kb: Path) -> str:
    import ai_copy  # noqa: PLC0415

    records_folder = folder_in(kb)
    in_folder = ("-c", "core.autocrlf=false", f"--git-dir={repository.common_folder(kb)}", f"--work-tree={records_folder}")
    index = {"GIT_INDEX_FILE": str(records_folder.with_name("index"))}
    ai_copy.git(records_folder, *in_folder, "add", "-A", "-f", ".", env=index)
    return ai_copy.git(records_folder, *in_folder, "write-tree", env=index).strip()


def move_branch(kb: Path, tree: str, parents: list[str], subject: str) -> None:
    import ai_copy  # noqa: PLC0415

    commit_id = ai_copy.git(kb, "commit-tree", tree, *(word for parent in parents for word in ("-p", parent)), "-m", subject,
                            env=AUTHOR).strip()
    ai_copy.git(kb, "update-ref", BRANCH, commit_id)


def join(kb: Path, other_commit: str) -> None:
    """Take the commits of another computer into the branch and the folder."""
    import ai_copy  # noqa: PLC0415

    with LOCK:
        commit(kb)
        own_commit = ai_copy.commit_id(kb, BRANCH)
        if ai_copy.git(kb, "merge-base", "--is-ancestor", other_commit, own_commit, check=False) is not None:
            return
        shared_commit = (ai_copy.git(kb, "merge-base", own_commit, other_commit, check=False) or "").split("\n")[0]
        own_documents = documents_at(kb, own_commit)
        joined_documents = merged(documents_at(kb, shared_commit), own_documents, documents_at(kb, other_commit))
        records_folder = folder_in(kb)
        for path, document in joined_documents.items():
            if document != own_documents.get(path):
                write(records_folder / path, text_of(document))
        for path in own_documents.keys() - joined_documents.keys():
            (records_folder / path).unlink(missing_ok=True)
        if shared_commit == own_commit:
            ai_copy.git(kb, "update-ref", BRANCH, other_commit)
        else:
            move_branch(kb, tree_of_folder(kb), [own_commit, other_commit], MERGE_SUBJECT)
        # The sync at work sends them.
        LOCK.forget(kb)


def sync(kb: Path) -> None:
    """Commit the latest records and make the branch equal here and on GitHub, when the KB has a repository there."""
    import ai_copy  # noqa: PLC0415

    open_folder(kb)
    commit(kb)
    if not origin_of(kb):
        return
    for attempt in range(1, N_OF_PUSH_ATTEMPTS + 1):
        commit_by_branch = {branch: commit_id for commit_id, branch in (
            line.split("\t") for line in ai_copy.network_git(kb, "ls-remote", "--heads", "origin").splitlines())}
        if not commit_by_branch:
            # GitHub makes the first branch it gets the default one: the notes go before.
            return
        remote_commit = commit_by_branch.get(BRANCH, "")
        if remote_commit and remote_commit != ai_copy.commit_id(kb, BRANCH):
            ai_copy.network_git(kb, "fetch", "-q", "origin", f"+{BRANCH}:{REMOTE_BRANCH}")
            join(kb, ai_copy.commit_id(kb, REMOTE_BRANCH))
        if remote_commit == ai_copy.commit_id(kb, BRANCH):
            return
        if settings.is_cloud_session():
            # There git reaches GitHub through a proxy with the user's access, and every repository looks public. The user's
            # own computer has checked this one before the first push.
            if not remote_commit:
                return
        else:
            require_private_remote(kb)
        try:
            ai_copy.network_git(kb, "push", "-q", "origin", f"{BRANCH}:{BRANCH}")
            ai_copy.git(kb, "update-ref", REMOTE_BRANCH, BRANCH)
            return
        except ai_copy.Invalid:
            # Another computer can push between the fetch and the push: the next round takes its commits in.
            if attempt == N_OF_PUSH_ATTEMPTS:
                raise


def require_private_remote(kb: Path) -> None:
    """Refuse a repository that anyone can read, or whose host gives no clear answer."""
    import ai_copy  # noqa: PLC0415

    sys.path.append(str(HERE.parent / "hooks" / "git"))
    import check_push  # noqa: PLC0415

    chosen = (ai_copy.git(kb, "config", "--type=bool", "--get", "remote.origin.kulmine-public", check=False) or "").strip()
    address = check_push.web_address(origin_of(kb))
    is_public = chosen == "true" if chosen else check_push.is_public(address) if address else False
    if is_public is not False:
        raise ai_copy.Invalid(NOT_PRIVATE if is_public else UNKNOWN_VISIBILITY.format(kb=kb))


def sync_state(kb: Path) -> dict:
    """The time of the last sync of the records and its `error`, "" when it went well."""
    return read(folder_in(kb).with_name("sync.json")) or {"at": 0, "error": ""}


def keep_sync_state(kb: Path, error: str) -> None:
    try:
        write(folder_in(kb).with_name("sync.json"), text_of({"at": time.time(), "error": error}))
    except OSError:
        pass


def save_errors(kb: Path, step) -> str:
    """Run a step on the branch, and keep its error for the KB settings: the records on disk are safe, and the next step
    takes them along."""
    try:
        step(kb)
    except (OSError, git_error()) as error:
        keep_sync_state(kb, str(error))
        return str(error)
    return ""


def sync_and_record(kb: Path) -> str:
    """Sync the records, and return the error, "" when it went well."""
    error = save_errors(kb, sync)
    if not error:
        keep_sync_state(kb, "")
    return error


def start_sync(kb: Path) -> None:
    """Sync in a program of its own, so the user waits for no network."""
    import page_data  # noqa: PLC0415

    if not origin_of(kb):
        return
    environment = {**os.environ, "KULMINE_APP_HOME": str(page_data.HOME), "KULMINE_CONFIG_HOME": str(kb_module.CONFIG.parent)}
    try:
        subprocess.Popen([sys.executable, str(HERE / "records.py"), "_sync", str(kb)], env=environment, start_new_session=True,
                         cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        keep_sync_state(kb, str(error))


def sync_once(kb: Path) -> None:
    """The sync of `start_sync`. While one waits for its turn, the next ones leave the work to it."""
    if fcntl is None:
        sync_and_record(kb)
        return
    with app_file("records-waiting.lock").open("w") as waiting, app_file("records-sync.lock").open("w") as running:
        try:
            fcntl.flock(waiting, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        fcntl.flock(running, fcntl.LOCK_EX)
        time.sleep(SECONDS_TO_GATHER_CHANGES)
        fcntl.flock(waiting, fcntl.LOCK_UN)
        sync_and_record(kb)


def keep_up(now: float) -> None:
    """The regular work of the web app on the records: the changes of other computers, and the ones a missing network left here."""
    kb = kb_module.connected()
    if kb and folder(kb) and now - sync_state(kb)["at"] >= SECONDS_BETWEEN_SYNCS:
        sync_and_record(kb)


def carry(old_kb: Path, new_kb: Path) -> None:
    """Give the KB the user has just connected the records of the one before it, apart from the ones on its notes."""
    old_folder, new_folder = folder(old_kb), folder(new_kb)
    if old_folder is None or new_folder is None or old_folder == new_folder:
        return
    with LOCK:
        for path, document in documents_in(old_folder).items():
            if not path.startswith("notes/"):
                write(new_folder / path, text_of(merged({}, read(new_folder / path), document)))


# ---------------------------------------------------------------------------------------------------------------------
# The key of a project, and paths that mean the same on every computer.

@lru_cache(maxsize=None)
def _origin_in(config: Path, _changed_at: int) -> str:
    completed = subprocess.run(["git", "config", "--file", str(config), "--get", "remote.origin.url"], capture_output=True, text=True)
    return completed.stdout.strip()


def origin_of(root: Path) -> str:
    """The address of the repository's `origin`, "" without one."""
    try:
        config = repository.common_folder(root) / "config"
        return _origin_in(config, config.stat().st_mtime_ns)
    except OSError:
        return ""


def key_of_address(url: str) -> str:
    """The key of the project at the address of its `origin`; "" for a folder of this computer. A cloud session reaches GitHub
    through a proxy on its own computer, at `http://…@127.0.0.1:<port>/git/<owner>/<name>`."""
    sys.path.append(str(HERE.parent / "hooks" / "git"))
    import check_push  # noqa: PLC0415

    address = urllib.parse.urlsplit(check_push.web_address(url) or "")
    if not address.hostname:
        return ""
    parts = [part for part in address.path.removesuffix("/").removesuffix(".git").split("/") if part]
    host = address.hostname
    if host in ("127.0.0.1", "localhost") and len(parts) == 3 and parts[0] == "git":
        host, parts = "github.com", parts[1:]
    return "/".join(re.sub(r"[^\w.-]|^\.+", "-", part) for part in [host, *parts]).casefold() if parts else ""


def new_key(main: Path) -> str:
    """The key of a project: from its `origin`, else from its first commit, which every copy of the repository has, else from
    its folder."""
    if key := key_of_address(origin_of(main)):
        return key
    first_commits = (repository.git(main, "rev-list", "--max-parents=0", "HEAD") or "").split()
    return f"local/{min(first_commits)[:16]}" if first_commits else \
        WITHOUT_COMMITS + hashlib.sha256(str(main).encode()).hexdigest()[:16]


def main_folder(root: Path) -> Path:
    return repository.main_checkout(str(root)) or root


def project_key(root: Path) -> str:
    """The key of the project around the checkout at `root`. A repository that changes address takes its records along."""
    import page_data  # noqa: PLC0415

    main = main_folder(root)
    origin = origin_of(main)
    known_projects = page_data.stored_json(KEYS)
    known = known_projects.get(str(main)) or {}
    if known.get("origin") == origin and not known["key"].startswith(WITHOUT_COMMITS):
        return followed_key(known["key"])
    key = new_key(main)
    if known.get("key") != key or known.get("origin") != origin:
        if known and known["key"] != key:
            is_shared = any(other["key"] == known["key"] for folder, other in known_projects.items() if folder != str(main))
            change_key(known["key"], key, is_shared)
        try:
            with page_data.changed_json(KEYS) as projects:
                projects[str(main)] = {"key": key, "origin": origin}
        except OSError:
            pass  # A sandbox closes the app's folder: the next program finds the key again.
    return followed_key(key)


def followed_key(key: str) -> str:
    """The present key of a project whose repository changed address on another computer."""
    records_folder = folder()
    seen_keys = {key}
    while records_folder and (next_key := read(records_folder / "projects" / key / NEW_KEY).get("key")) and next_key not in seen_keys:
        key = next_key
        seen_keys.add(key)
    return key


def change_key(old_key: str, key: str, is_shared: bool) -> None:
    """Take the records of a project to its new key. While another clone of this computer keeps the old one, as beside a fork,
    the records there stay too."""
    records_folder = folder()
    old_folder = records_folder and records_folder / "projects" / old_key
    if not old_folder or not old_folder.is_dir():
        return
    with LOCK:
        for path, document in documents_in(old_folder).items():
            if path == NEW_KEY:
                continue
            target = records_folder / "projects" / key / path
            write(target, text_of(merged({}, read(target), document)))
            if not is_shared:
                (old_folder / path).unlink()
        # A key the project had once and has again leads nowhere else.
        (records_folder / "projects" / key / NEW_KEY).unlink(missing_ok=True)
        if not is_shared:
            write(old_folder / NEW_KEY, text_of({"key": key}))


def root_of(key: str) -> Path | None:
    """The main checkout of the project on this computer."""
    import page_data  # noqa: PLC0415

    return next((Path(root) for root, known in page_data.stored_json(KEYS).items()
                 if followed_key(known["key"]) == key and Path(root).is_dir()), None)


def project_folder(root: Path) -> Path | None:
    """The folder with the records of the project around the checkout at `root`; None without a KB for them."""
    records_folder = folder()
    if records_folder is None or is_temporary(str(root)) != is_temporary(str(records_folder)):
        return None
    return records_folder / "projects" / project_key(root)


def portable(path: str) -> str:
    """A path of this computer as the records write it: a file of the KB, of the agent's version of it, or of a project, by the
    project's key. Any other path stays."""
    kb = kb_module.connected()
    if not os.path.isabs(path) or kb is None:
        return path
    file = Path(path)
    for name, root in (("kb", kb), ("ai-kb", kb.with_name(f"{kb.name}-ai"))):
        if file.is_relative_to(root):
            return f"@{name}::{file.relative_to(root).as_posix()}"
    existing_folder = next((folder for folder in (file, *file.parents) if folder.is_dir()), Path("/"))
    root = repository.checkout(str(existing_folder)) or (file if existing_folder == file else None)
    if root is None or project_folder(root) is None or not (relative := relative_to(file, root)):
        return path
    return f"@project:{project_key(root)}:{relative}"


def relative_to(file: Path, root: Path) -> str:
    """The path of a file from a folder, "." for the folder itself; "" outside it."""
    for candidate in (file, file.resolve()):
        if candidate.is_relative_to(root):
            return candidate.relative_to(root).as_posix()
    return ""


def on_this_computer(path: str) -> str:
    """The path of this computer for one that `portable` wrote; unchanged when the project is not here."""
    place = PORTABLE.fullmatch(path)
    if place is None:
        return path
    kb = kb_module.connected()
    root = root_of(place[2]) if place[1] == "project" else kb and (kb if place[1] == "kb" else kb.with_name(f"{kb.name}-ai"))
    return str(root / place[3]) if root else path


# ---------------------------------------------------------------------------------------------------------------------
# The reviews of a project.

def are_reviews_in_project(root: Path) -> bool:
    """Whether the project keeps its reviews in its own repository. A configuration nobody can read leaves them where they are."""
    try:
        return settings.read_config(root).get("reviews") == "project"
    except ValueError:
        return any((main_folder(root) / settings.CONFIG.parent / name).is_file() for name in REVIEWS)


def review_file(root: Path, name: str) -> Path:
    """The file with the project's reviews: `approvals.json` or `disabled.json`, in the KB or in `.kulmine/` of the checkout."""
    in_checkout = root / settings.CONFIG.parent / name
    own_folder = project_folder(root)
    if own_folder is None:
        return in_checkout
    if are_reviews_in_project(root):
        give_back(root, own_folder / name)
        return in_checkout
    if settings.is_cloud_session():
        # The clone's file is the project's: a move there would end in the agent's commits.
        return own_folder / name if (own_folder / name).is_file() or not in_checkout.is_file() else in_checkout
    try:
        take_in(main_folder(root), own_folder, name)
    except OSError:
        # A sandbox closes the KB to this program: the next one moves the file.
        return in_checkout
    return own_folder / name


def take_in(main: Path, own_folder: Path, name: str) -> None:
    """Move the reviews in the main checkout into the KB, with the ones nobody committed. An older version of the file, back
    with a branch or on another computer, brings only the changes the KB never had."""
    file = main / settings.CONFIG.parent / name
    if not file.is_file():
        return
    with LOCK:
        try:
            content = file.read_bytes()
            project_state = json.loads(content)
        except (OSError, ValueError):
            return
        git_path = file.relative_to(main).as_posix()
        blob = blob_of(content)
        taken_file = own_folder / TAKEN_IN
        taken_blobs = read(taken_file).get(name) or []
        committed_blob = (repository.git(main, "rev-parse", "-q", "--verify", f"HEAD:{git_path}") or "").strip()
        if blob in taken_blobs:
            if blob != committed_blob:
                keep_original(main, file)
            return
        history = (repository.git(main, "log", "--format=", "--raw", "--no-abbrev", "--no-renames", "--", git_path) or "").splitlines()
        earlier_blobs = [line.split()[3] for line in history if line.startswith(":") and line.split()[3].strip("0")]
        base_blob = next((earlier_blob for earlier_blob in earlier_blobs if earlier_blob in taken_blobs), "")
        try:
            base = json.loads(repository.git(main, "cat-file", "blob", base_blob) or "{}") if base_blob else {}
        except ValueError:
            base = {}
        # An approval missing from the file may be one it never had, so the move takes nothing out of the KB.
        additions = merged({}, project_state, base)
        kb_state = merged(base, read(own_folder / name), additions)
        write(own_folder / name, text_of(kb_state))
        write(taken_file, text_of({**read(taken_file), name: list(dict.fromkeys([*taken_blobs, *earlier_blobs, blob]))}))
        if read(own_folder / name) == kb_state:
            keep_original(main, file)


def blob_of(content: bytes) -> str:
    """The name git gives to a file with this content."""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def keep_original(main: Path, file: Path) -> None:
    """Take a file whose content is in the KB out of its place, and keep it in the app's own folder."""
    copy = app_file(KEPT_ORIGINALS) / hashlib.sha256(str(main).encode()).hexdigest()[:12] / f"{time.time_ns()}-{file.name}"
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(file, copy)


def give_back(root: Path, kb_file: Path) -> None:
    """Move the reviews out of the KB into the project's main checkout, once the project keeps them itself."""
    if not kb_file.is_file() or settings.is_cloud_session():
        return
    file = main_folder(root) / settings.CONFIG.parent / kb_file.name
    with LOCK:
        write(file, text_of(merged({}, read(kb_file), read(file))))
        kb_file.unlink()
        taken_file = kb_file.with_name(TAKEN_IN)
        write(taken_file, text_of({name: blobs for name, blobs in read(taken_file).items() if name != kb_file.name}))


# ---------------------------------------------------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    if argv[:1] == ["_sync"]:
        sync_once(Path(argv[1]))
        return 0
    parser = argparse.ArgumentParser(prog="kulmine records", description="Your approvals, comments, disabled parts, corrections and "
                                     "replies on pages, in your KB.")
    parser.add_argument("action", nargs="?", choices=("path", "sync"), default="path",
                        help="print the folder with the project's records (default), or bring them level with GitHub")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR", help="a folder of the project (default: the current one)")
    options = parser.parse_args(argv)
    root = repository.checkout(str(options.root)) or options.root.resolve()
    # Asking for the reviews moves the ones still in the project.
    files = [review_file(root, name) for name in REVIEWS]
    kb = kb_module.connected()
    if options.action == "sync" and kb and folder(kb):
        if error := sync_and_record(kb):
            print(f"kulmine records: {error}", file=sys.stderr)
            return 1
    print(files[0].parent)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
