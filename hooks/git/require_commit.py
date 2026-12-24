#!/usr/bin/env python3
"""Hold a turn while files its session changed are uncommitted, since only a commit leads a change back to its session.

`hooks/stop/end_turn.py` runs this check after the verifier. The rules the agent reads are in `rules.md` beside this
script; `guides/inject_guides.py` gives them to the main session at its start, so it can commit before it writes its
reply. `commits` in `hooks/settings.py` turns both off.

- **Changes.** A file counts when git shows it as changed and this session, its subagents included, wrote it last
  (`written_by_session`). When somebody else wrote it later, it counts until a commit holds it.
- **Checkouts.** Each repository, worktree and submodule the session wrote in counts. A repository in a temporary folder
  is a throwaway one, unless the session is in it.
- **Requests.** Asked once, the agent hears no more until it tries to commit, so "don't commit" holds for the rest of the
  session. After a commit only the files written since the request count: it left the others out on purpose. After a
  commit that failed they all count again. `end_turn.py` keeps the time of the last request and adds it to the event.

Silent while a subagent or a workflow is at work, since its files are half done, and in a checkout where a merge, a rebase
or the like is under way.
"""

from __future__ import annotations

import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repository import GIT, checkout, git, git_folder, throwaway_folders  # noqa: E402
from settings import is_on  # noqa: E402
from transcript import AGENT_TASKS, Call, change_times, writing_calls, written_by_session  # noqa: E402

RULES = Path(__file__).resolve().parent / "rules.md"
COMMIT = re.compile(GIT + r"commit\b")
IN_PROGRESS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply")
MAX_FILES = 10
REASON = ("kulmine: these files changed while this session worked and are uncommitted:\n\n{places}\n\nCommit your changes "
          "in them by these rules, then write your final reply again:\n\n{rules}")


def checkouts(calls: list[Call], cwd: Path) -> list[Path]:
    """The checkouts the `calls` may have written in, without the throwaway ones and the ones with the setting off."""
    throwaway = throwaway_folders(cwd)
    # A program or an MCP tool without a word that writes may still have written the file it names, where it ran.
    found = {checkout(str(cwd))}.union(
        *(call.checkouts if call.is_writing else {checkout(call.folder)} for call in calls)) - {None}
    return sorted(root for root in found if throwaway.isdisjoint(root.parents) and is_on("commits", root))


def changed_files(root: Path) -> list[str]:
    """The files git shows as changed. It lists a folder for a repository inside this one, such as a worktree, whose files
    are its own. New files are left out where the user hides them, as in a home folder under git."""
    hides_new_files = (git(root, "config", "status.showUntrackedFiles") or "").strip() in ("no", "false")
    status = git(root, "status", "--porcelain", "-z", "--no-renames", "--ignore-submodules=dirty",
                 "--untracked-files=" + ("no" if hides_new_files else "all")) or ""
    return [entry[3:] for entry in status.split("\0") if entry and not entry.endswith("/")]


def commit_times(root: Path, start: float) -> dict[str, int]:
    """The second of the last commit from `start` on that holds each file, among the ones made in this checkout, on any
    branch. A rebase makes none: it moves commits."""
    reflog = git(root, "log", "--walk-reflogs", "--grep-reflog=^commit", f"--since=@{int(start)}", "-m", "--name-only", "-z",
                 "--format=%x1e%ct", "HEAD", "--") or ""
    second_by_path = {}
    for commit in reflog.split("\x1e")[1:]:
        second, *paths = commit.split("\0")
        for path in paths:
            second_by_path.setdefault(path.lstrip("\n"), int(second))
    return second_by_path


def left_uncommitted(root: Path, calls: list[Call]) -> list[str]:
    """The files of the checkout with changes the `calls` made and no commit holds."""
    if any((git_folder(root) / name).exists() for name in IN_PROGRESS):
        return []
    moment_by_path = written_by_session(root, calls, changed_files(root), counts_doubts=False)
    overwritten = {path: moment for path, moment in moment_by_path.items() if moment not in change_times(root / path)}
    second_by_path = commit_times(root, min(overwritten.values())) if overwritten else {}
    return sorted(path for path, moment in moment_by_path.items()
                  if path not in overwritten or second_by_path.get(path, 0) < int(moment))


def branch(root: Path) -> str:
    """The branch a commit would land on, named as the default one when it is: from there the agent opens a new one. The
    first commit of an empty repository belongs on its only branch."""
    name = (git(root, "symbolic-ref", "--short", "-q", "HEAD") or "").strip()
    if not name:
        return "a detached HEAD"
    remote_default = (git(root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD") or "").strip()
    default_names = {remote_default.partition("/")[2]} if remote_default else {
        "main", "master", (git(root, "config", "init.defaultBranch") or "").strip()}
    has_commits = git(root, "rev-parse", "-q", "--verify", "HEAD") is not None
    return ("the default branch " if name in default_names and has_commits else "") + f"`{name}`"


def place(root: Path, paths: list[str], cwd: Path) -> str:
    """One line with the files of a checkout, as seen from `cwd`, and the branch they are on."""
    listed = ", ".join(f"`{os.path.relpath(root / path, cwd)}`" for path in paths[:MAX_FILES])
    more = f" and {len(paths) - MAX_FILES} more" if len(paths) > MAX_FILES else ""
    return f"- {listed}{more} on {branch(root)}"


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or any(task.get("type") in AGENT_TASKS for task in event.get("background_tasks") or []):
        return
    cwd, asked_at = Path(event.get("cwd") or os.getcwd()).resolve(), event.get("commit_asked_at") or 0
    calls = writing_calls(event.get("transcript_path")) or []
    recent_calls = [call for call in calls if (call.end or call.start) > asked_at]
    commit_calls = [call for call in recent_calls if COMMIT.search(call.command)]
    if asked_at and not commit_calls:
        return

    def to_commit(root: Path) -> str:
        """The `place` of the files left to commit in the checkout, or an empty string."""
        has_failed = any(root in call.checkouts for call in commit_calls) and not commit_times(root, asked_at)
        paths = left_uncommitted(root, calls if has_failed else recent_calls)
        return place(root, paths, cwd) if paths else ""

    with ThreadPoolExecutor() as pool:  # Git takes most of the time, and a session may work in tens of checkouts.
        places = [*filter(None, pool.map(to_commit, checkouts(recent_calls, cwd)))]
    if places:
        rules = RULES.read_text(encoding="utf-8").partition("\n\n")[2].strip()
        print(json.dumps({"decision": "block", "reason": REASON.format(places="\n".join(places), rules=rules)},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
