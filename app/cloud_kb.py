"""The user's KB in a cloud session, whose computer starts empty: a clone of the KB's repository with the notes
alone.

The project names the repository in `.kulmine/config.json`: `{"kb": {"repository": "owner/name"}}`. A cloud session
reaches only the repositories attached to it, and the KB cannot be attached from the start: a session opened on
several repositories loads no project hooks, kulmine's included. So the session opens on the project alone, the hook at
its start asks the agent to attach the KB (the session's `add_repo` tool), and the hook after that tool opens it here
(`hooks/kb/open_cloud_kb.py`).

The clone goes beside the project, where the session itself puts an attached repository, and leaves out the attachments
and the folders the user excluded from kulmine, so it takes a few seconds. From there everything works as on the user's
computer: `kb.connect` records it and the agent's branch is checked out beside it (`ai_copy`), with its commits sent
back to GitHub (`ai_copy.sync`), and the user's approvals, comments and corrections come along (`records.py`), since the computer of a cloud session is discarded with it.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import ai_copy  # noqa: E402
import kb  # noqa: E402
import settings  # noqa: E402

REPOSITORY = re.compile(r"[\w.-]+/[\w.-]+")
# The author of the agent's commits when the session's git has none.
FALLBACK_IDENTITY = {"user.name": "Claude", "user.email": "noreply@anthropic.com"}


def configured_repository(project: Path) -> str:
    """The KB's repository, `owner/name`, that the project's config names; "" when it names none."""
    try:
        config = json.loads((settings.project(project) / settings.CONFIG).read_text(encoding="utf-8"))
        # A project may still name the repository under `vault`, the key of older versions.
        repository = str((config.get("kb") or config["vault"])["repository"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""
    if not REPOSITORY.fullmatch(repository):
        raise ai_copy.Invalid(f'"kb.repository" in .kulmine/config.json is "{repository}": write it as owner/name')
    return repository


class OutOfReach(ai_copy.Invalid):
    """GitHub refused the clone: the session has not attached the KB's repository, or the user cannot read it."""


def folder_of(project: Path, repository: str) -> Path:
    """Where the KB goes: beside the project, the folder a cloud session gives to a repository it attaches."""
    return project.resolve().parent / repository.split("/")[1]


def clone(repository: str, folder: Path) -> None:
    """Clone the KB into `folder` with the notes alone on disk. git downloads a file's content only when it checks
    the file out, so the attachments and the excluded folders are never downloaded. The clone takes its final name when
    it is whole: a session stopped halfway starts over."""
    partial = folder.with_name(folder.name + ".partial")
    if partial.exists():
        shutil.rmtree(partial)
    try:
        ai_copy.network_git(folder.parent, "clone", "-q", "--filter=blob:none", "--no-checkout",
                            f"https://github.com/{repository}", str(partial))
    except ai_copy.Invalid as error:
        raise OutOfReach(str(error)) from error
    keep_only_notes(partial)
    partial.rename(folder)


def keep_only_notes(folder: Path) -> None:
    """Make a clone of the KB the one kulmine works on in a cloud session: every branch with its history, which the
    merges need, and on disk the notes alone. A clone the session made itself has the last commit of one branch, and
    every file."""
    ai_copy.git(folder, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    if ai_copy.git(folder, "rev-parse", "--is-shallow-repository").strip() == "true":
        ai_copy.network_git(folder, "fetch", "-q", "--unshallow", "--filter=blob:none", "origin")
    for name, fallback in FALLBACK_IDENTITY.items():
        if not (ai_copy.git(folder, "config", "--get", name, check=False) or "").strip():
            ai_copy.git(folder, "config", name, fallback)
    ai_copy.git(folder, "config", ai_copy.NOTES_ONLY, "true")
    # kulmine's settings first: they name the folders to leave out.
    ai_copy.network_git(folder, "sparse-checkout", "set", "--no-cone", f"/{ai_copy.KULMINE_FOLDER}/")
    ai_copy.network_git(folder, "checkout", "-q", ai_copy.kb_branch(folder))
    ai_copy.network_git(folder, "sparse-checkout", "set", "--no-cone", *ai_copy.checkout_patterns(folder))


def connect(folder: Path) -> Path:
    """Connect the KB's clone at `folder`, with the agent's branch beside it."""
    if not ai_copy.is_repository(folder):
        raise ai_copy.Invalid(f"{folder} is not a clone of the KB's repository")
    if not ai_copy.is_notes_only(folder):
        keep_only_notes(folder)
    ai_copy.ensure_copy(folder)
    return kb.connect(str(folder))


def open_kb(project: Path) -> Path | None:
    """The KB the project names, cloned when it is missing, and connected. None when the project names no KB."""
    repository = configured_repository(project)
    if not repository:
        return None
    folder = folder_of(project, repository)
    if not folder.exists():
        clone(repository, folder)
    return connect(folder)
