"""The project's verify skill, the recipe the verifier follows to start the app and use it: whether a session loads one,
and the user's request to write one."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from code_snapshot import git  # noqa: E402

SKILL = Path(".claude") / "skills" / "verify" / "SKILL.md"
REQUEST = Path(__file__).with_name("skill_request.md")


def has_verify_skill(root: Path, folder: Path) -> bool:
    """Whether a session in `folder` loads a verify skill: from the folder, from one above it up to the checkout's
    `root`, or from the main checkout of a worktree, where a skill git ignores stays."""
    folders = [parent for parent in (folder, *folder.parents) if root in (parent, *parent.parents)]
    git_dir = root / (git(root, "rev-parse", "--git-common-dir") or ".git").strip()
    return any((parent / SKILL).is_file() for parent in (*folders, git_dir.parent))
