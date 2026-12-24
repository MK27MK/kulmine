"""The code of a checkout at one moment, and the code that changed since.

`snapshot` keeps the commit, the version of each file that differs from it and the text of the code among them, small
enough for a session's state file. `changes_since` names the files that differ from a snapshot, committed or not, and
`diff_since` gives the lines.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import time
from pathlib import Path

# Files whose change can alter the running program's behavior; docs, pages, harness files and data are left out.
CODE_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".css", ".scss", ".sass",
    ".rs", ".go", ".java", ".kt", ".kts", ".swift", ".m", ".mm", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs",
    ".rb", ".php", ".ex", ".exs", ".dart", ".scala", ".sql", ".sh", ".html",
}
CODE_NAMES = {"package.json", "pyproject.toml", "Cargo.toml", "go.mod", "Package.swift", "Gemfile", "Dockerfile"}
# The folders of harness files and pages, separate from the program.
HARNESS_DIRS = {".claude", ".kulmine"}
NOT_CODE_DIRS = HARNESS_DIRS | {".github", "docs", "vendor", "node_modules"}
# The uncommitted code a snapshot keeps for the diff, and the limits of the diff.
MAX_KEPT_BYTES = 400_000
MAX_DIFF_CHARS = 8000
MAX_DIFF_SECONDS = 15


def git(root: Path, *args: str, stdin: str = "") -> str | None:
    """The text a git command prints, with accented file names unquoted, or None when it fails. Exit code 1 is an
    answer: `diff` found differences, `check-ignore` found no ignored file."""
    try:
        completed = subprocess.run(["git", "-C", str(root), "-c", "core.quotePath=false", *args], input=stdin,
                                   capture_output=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode in (0, 1) else None


def repo_root(cwd: Path) -> Path | None:
    top = git(cwd, "rev-parse", "--show-toplevel")
    return Path(top.strip()) if top else None


def empty_tree(root: Path) -> str:
    """The commit-like id that every file of the working tree differs from."""
    return (git(root, "hash-object", "-t", "tree", os.devnull) or "").strip()


def head_commit(root: Path) -> str:
    """The commit the working tree is on, or the empty tree in a repository without one."""
    return (git(root, "rev-parse", "HEAD") or "").strip() or empty_tree(root)


def commit_at(root: Path, moment: float) -> str:
    """The commit the working tree was on at `moment`. A worktree or a clone made later counts from the commit it
    started on, and a repository made later from the empty tree."""
    log = git(root, "log", "-g", "--date=unix", "--format=%gd %H %gs", "HEAD") or ""
    moves = re.findall(r"@\{(\d+)\} (\w+) (.*)", log)  # Newest first.
    for moved_at, commit, _ in moves:
        if int(moved_at) < int(moment):
            return commit
    if not moves:
        return head_commit(root)
    _, first_commit, first_move = moves[-1]
    return empty_tree(root) if first_move.startswith("commit (initial)") else first_commit


def is_in(path: str, folder_names: set[str]) -> bool:
    return not folder_names.isdisjoint(Path(path).parts[:-1])


def is_code(path: str) -> bool:
    return not is_in(path, NOT_CODE_DIRS) and (Path(path).suffix in CODE_SUFFIXES or Path(path).name in CODE_NAMES)


def changed_files(root: Path, commit: str) -> list[str]:
    """The files that differ from `commit` in the working tree, committed or not, untracked included, harness files left
    out."""
    tracked = git(root, "diff", "--name-only", "--no-renames", commit, "--") or ""
    untracked = git(root, "ls-files", "--others", "--exclude-standard") or ""
    return sorted({path for path in (tracked + untracked).splitlines() if not is_in(path, HARNESS_DIRS)})


def changed_at(path: Path) -> float:
    """When a file was last written; for a deleted one, when its folder last gained or lost an entry."""
    while not path.exists():
        path = path.parent
    return path.stat().st_mtime


def file_versions(root: Path, paths: list[str]) -> dict[str, str | int]:
    """The version of each of `paths`, by path: the content hash of a code file, the time of the last write of any
    other, which may be a large data file, and "<deleted>" for a missing one."""
    versions = {}
    for path in paths:
        try:
            versions[path] = (hashlib.sha256((root / path).read_bytes()).hexdigest() if is_code(path)
                              else (root / path).stat().st_mtime_ns)
        except OSError:
            versions[path] = "<deleted>"
    return versions


def code_texts(root: Path, paths: list[str]) -> dict[str, str | None]:
    """The text of each code file of `paths`, by path; None for one that `MAX_KEPT_BYTES` leaves out."""
    text_by_path, n_of_bytes_left = {}, MAX_KEPT_BYTES
    for path in filter(is_code, paths):
        try:
            content = (root / path).read_bytes()
        except OSError:
            content = b""  # A deleted file.
        is_kept = len(content) <= n_of_bytes_left
        text_by_path[path] = content.decode("utf-8", "replace") if is_kept else None
        n_of_bytes_left -= len(content) if is_kept else 0
    return text_by_path


def snapshot(root: Path, moment: float | None = None) -> dict:
    """The checkout as it is now, for `changes_since`: its commit, the version of each file that differs from it and the
    text of the code among them. With a `moment`, the checkout as it was then, as far as git and the files can tell:
    what was written later counts as the commit of that moment has it."""
    commit = commit_at(root, moment) if moment else head_commit(root)
    paths = [path for path in changed_files(root, commit) if not moment or changed_at(root / path) < moment]
    return {"at": moment or time.time(), "commit": commit, "versions": file_versions(root, paths),
            "texts": code_texts(root, paths)}


def changes_since(root: Path, base: dict) -> dict[str, str | int]:
    """The version of each file that differs from the snapshot `base`, by path."""
    versions = file_versions(root, sorted({*changed_files(root, base["commit"]), *base["versions"]}))
    return {path: version for path, version in versions.items() if version != base["versions"].get(path)}


def diff_since(root: Path, base: dict, paths: list[str]) -> tuple[str, bool]:
    """The lines that changed in `paths` since `base`, cut at `MAX_DIFF_CHARS`, and whether all of them are there."""
    diff, is_whole, gives_up_at = "", True, time.monotonic() + MAX_DIFF_SECONDS
    for path in paths:
        if len(diff) > MAX_DIFF_CHARS or time.monotonic() > gives_up_at:
            is_whole = False
            break
        base_text = (base["texts"][path] if path in base["texts"]
                     else git(root, "show", f"{base['commit']}:{path}") or "")
        file = path if (root / path).exists() else os.devnull
        file_diff = "" if base_text is None else git(
            root, "diff", "--no-index", "--no-color", "--no-ext-diff", "--no-textconv", "--ignore-cr-at-eol", "--", "-",
            file, stdin=base_text) or ""
        _, first_hunk, more_hunks = file_diff.partition("\n@@")
        is_whole = is_whole and bool(first_hunk)
        # A binary or a very large file has no lines to show.
        diff += f"--- {path}\n+++ {path}{first_hunk}{more_hunks}" if first_hunk else f"{path}: lines not shown\n"
    return diff[:MAX_DIFF_CHARS], is_whole and len(diff) <= MAX_DIFF_CHARS
