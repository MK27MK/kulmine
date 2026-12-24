#!/usr/bin/env python3
"""Hold a turn while files its session changed are uncommitted, since only a commit leads a change back to its session.

`hooks/stop/end_turn.py` runs this check once a turn, after the verifier. The rules the agent reads are in `rules.md`
beside this script; `guides/inject_guides.py` gives them to the main session at its start, so it can commit before it
writes its reply. `commits` in `hooks/settings.py` turns both off.

- **Whose change.** A file counts when git shows it as changed and this session, its subagents included, wrote it after
  the file's last commit (`written_by_session`). A later edit is the user's or another session's.
- **Which checkouts.** The one the session is in, and each worktree or submodule of the same repository it wrote in: an
  agent often works in a worktree while the session stays in the main folder.
- **How often.** Asked once, the agent hears of a file again only after the session writes it again, so "don't commit"
  holds in the turns that follow. `end_turn.py` keeps the time of the last request and adds it to the event.

Silent while background work or a wakeup is pending (the session is paused), outside a repository, and in a checkout
where a merge, a rebase or the like is under way.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repository import checkout, commit_moment, common_folder, git, git_folder  # noqa: E402
from transcript import WritingCall, writing_calls, written_by_session  # noqa: E402

RULES = Path(__file__).resolve().parent / "rules.md"
IN_PROGRESS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply")
MAX_FILES = 10
REASON = ("kulmine: this session left its changes to these files uncommitted:\n\n{places}\n\nCommit them by these rules, "
          "then write your final reply again:\n\n{rules}")


def checkouts(root: Path, calls: list[WritingCall]) -> list[Path]:
    """The session's checkout, then the other checkouts of its repository the `calls` wrote in."""
    family = common_folder(root)
    folders = {call.folder for call in calls} | {os.path.dirname(file) for call in calls for file in call.files}
    others = {checkout(folder) for folder in folders - {""}} - {root, None}
    return [root, *sorted(other for other in others
                          if family in (common_folder(other), *common_folder(other).parents))]


def changed_files(root: Path) -> list[str]:
    """The files git shows as changed, a renamed one under its new name. It lists a folder for a repository inside this
    one, such as a worktree, whose files are its own."""
    listed = git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--ignore-submodules=dirty") or ""
    paths, entries = [], iter(listed.split("\0"))
    for entry in filter(None, entries):
        if not entry.endswith("/"):
            paths.append(entry[3:])
        if "R" in entry[:2] or "C" in entry[:2]:
            next(entries, None)  # the old name
    return paths


def is_committed_since(root: Path, path: str, moment: float) -> bool:
    """Whether the current branch has a commit of the file from `moment` on."""
    sha, _, second = (git(root, "--literal-pathspecs", "log", "-1", f"--since=@{int(moment)}", "--format=%H %ct", "--",
                          path) or "").partition(" ")
    return bool(sha) and commit_moment(root, sha, int(second)) >= moment


def left_uncommitted(root: Path, calls: list[WritingCall], asked_at: float) -> list[str]:
    """The files of the checkout with changes this session has yet to commit and has not been asked about."""
    if any((git_folder(root) / name).exists() for name in IN_PROGRESS):
        return []
    time_by_path = written_by_session(root, calls, changed_files(root), counts_doubts=False)
    return [path for path, moment in time_by_path.items()
            if moment > asked_at and not is_committed_since(root, path, moment)]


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
    return f"`{name}`" + (", the default branch" if name in default_names and has_commits else "")


def place(root: Path, checkout_root: Path, paths: list[str]) -> str:
    """One line with the files as seen from `root`, the folder the session is in, and the branch they are on."""
    names = [os.path.relpath(checkout_root / path, root) for path in paths]
    listed = ", ".join(f"`{name}`" for name in names[:MAX_FILES])
    more = f" and {len(names) - MAX_FILES} more" if len(names) > MAX_FILES else ""
    return f"- {listed}{more} on {branch(checkout_root)}"


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or event.get("background_tasks") or event.get("session_crons"):
        return
    root = checkout(event.get("cwd") or os.getcwd())
    calls = writing_calls(event.get("transcript_path"))
    if root is None or not calls:
        return
    paths_by_checkout = {found: left_uncommitted(found, calls, event.get("commit_asked_at") or 0)
                         for found in checkouts(root, calls)}
    places = [place(root, found, paths) for found, paths in paths_by_checkout.items() if paths]
    if places:
        rules = RULES.read_text(encoding="utf-8").partition("\n\n")[2].strip()
        print(json.dumps({"decision": "block", "reason": REASON.format(places="\n".join(places), rules=rules)},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
