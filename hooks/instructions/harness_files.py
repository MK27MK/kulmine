#!/usr/bin/env python3
"""Recognize the harness files of a project: the files that instruct an agent.

A harness file, by its path inside its git repository: a `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or `SKILL.md`
anywhere; a `.md` file in a skill's folder other than its `README.md`; a `.md` file at any depth in `rules/`,
`agents/`, `output-styles/` or `commands/` at the root or under a `.claude/`, of the root or of a folder; a hook's
`hooks/<hook>/rules.md`. `mechanism` also names the way each one reaches the agent.

The harness review (`skills/self-improvement/instructing-agents/harness.md`) uses these commands; each takes `--root DIR` for another repository:

    kulmine harness [list]               print the repository's harness files, one path a line
    kulmine harness given                print kulmine's files with the rules the project's sessions get, then the ones it
                                         takes from the project's configuration and `PRODUCT.md`
    kulmine harness claude-md            print each CLAUDE.md with more than the import of its AGENTS.md
    kulmine harness claude-md --everywhere
                                         the same for the default branch of every project of the app's sidebar, one
                                         "project, file" a line, with the reason to leave a file alone (`unmoved_text.py`)
    kulmine harness claude-md --move [FILE...]
                                         move the rest of each one, or of each FILE, into its AGENTS.md, with its
                                         approvals and its comments
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
ISSUE_RULES = PLUGIN / "skills" / "config" / "issues.md"
MECHANISM_BY_NAME = {"CLAUDE.md": "instructions", "CLAUDE.local.md": "instructions", "AGENTS.md": "instructions", "SKILL.md": "skill"}
MECHANISM_BY_FOLDER = {"rules": "rule", "agents": "subagent", "output-styles": "output style", "commands": "command"}
# The folders of copied libraries, whose files belong to another project.
LIBRARY_FOLDERS = {"vendor", "node_modules"}
# The part of kulmine that each hook's rules serve, a key of `hooks/settings.py`. The other hooks' rules always hold.
SETTING_BY_HOOK = {"git": "commits", "instructions": "writing_checks", "issues": "result_comments", "kb": "kb_notes",
                   "sources": "source_checks", "verify": "verification", "writing": "writing_checks"}
STARTED_BY_USER = re.compile(r"^disable-model-invocation: *true *$", re.M)
COMMENT = re.compile(r"<!--.*?-->", re.S)
# A comment or a code block, where an import is only text.
QUOTED = re.compile(r"<!--.*?-->|^[ \t]*(`{3,}(?!`)|~{3,}(?!~)).*?(?:^[ \t]*\1|\Z)", re.S | re.M)


def git_root(folder: Path) -> Path:
    try:
        top = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True, timeout=10).stdout.strip()
        return Path(top).resolve()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return folder.resolve()


def mechanism(relative: str) -> str | None:
    """The way the file at `relative`, a path from its repository's root, reaches the agent: "instructions", "rule", "skill",
    "subagent", "command", "output style" or "hook rules". None for a file that instructs no agent."""
    parts = Path(relative).parts
    if not parts or not parts[-1].endswith(".md"):
        return None
    if parts[-1] in MECHANISM_BY_NAME:
        return MECHANISM_BY_NAME[parts[-1]]
    folders = parts[:-1]
    if ".claude" in folders:
        folders = folders[len(folders) - folders[::-1].index(".claude"):]
    if folders[:1] == ("skills",) and len(folders) >= 2:
        return None if parts[-1] == "README.md" else "skill"
    if folders and folders[0] in MECHANISM_BY_FOLDER:
        return MECHANISM_BY_FOLDER[folders[0]]
    return "hook rules" if len(folders) == 2 and folders[0] == "hooks" and parts[-1] == "rules.md" else None


def is_harness_path(relative: str) -> bool:
    """Whether a path relative to its repository's root names a harness file."""
    return mechanism(relative) is not None


def is_harness_file(file_path: str) -> bool:
    path = Path(os.path.realpath(file_path))
    root = git_root(path.parent if path.parent.is_dir() else Path.cwd())
    try:
        return is_harness_path(path.relative_to(root).as_posix())
    except ValueError:
        return False


def harness_files(root: Path) -> list[str]:
    """The project's own harness files, relative to its root."""
    try:
        listed = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "--", "*.md"],
                                capture_output=True, text=True, check=True, timeout=20).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    return sorted(path for path in listed.splitlines() if is_harness_path(path) and (root / path).is_file()
                  and not LIBRARY_FOLDERS & set(Path(path).parts))


def guides_hook():
    """The hook that injects the guides: it chooses the one on solutions for each project."""
    sys.path.insert(0, str(PLUGIN / "hooks" / "guides"))
    import inject_guides  # noqa: PLC0415

    return inject_guides


def given_files(root: Path) -> list[Path]:
    """kulmine's files with the rules the sessions of the project at `root` get: the ones of a part the project turned off
    stay out, and so do the skills only the user starts and, in a project without a tracker, the rules on issues."""
    sys.path.insert(0, str(PLUGIN / "hooks"))
    import settings  # noqa: PLC0415

    guides = [guide for guide in sorted((PLUGIN / "rules").glob("*.md"))
              if guide != guides_hook().SOLUTIONS and not settings.is_file_off(f"rules/{guide.name}", root)]
    if not guides_hook().scale_section(root):
        guides.append(guides_hook().MVP if guides_hook().has_chosen_mvp(root) else guides_hook().SOLUTIONS)
    hook_rules = [rules_file for rules_file in sorted((PLUGIN / "hooks").glob("*/rules.md"))
                  if rules_file.parent.name not in SETTING_BY_HOOK or settings.is_on(SETTING_BY_HOOK[rules_file.parent.name], root)]
    try:
        has_tracker = bool(settings.read_config(root).get("tracker"))
    except settings.Invalid:
        has_tracker = True
    skills = [skill for skill in sorted((PLUGIN / "skills").glob("*/SKILL.md"))
              if not STARTED_BY_USER.search(skill.read_text(encoding="utf-8").partition("\n---\n")[0])]
    skill_files = [file for skill in skills for file in sorted(skill.parent.glob("*.md")) if has_tracker or file != ISSUE_RULES]
    return guides + hook_rules + skill_files


def given_lines(root: Path) -> list[str]:
    """The rules kulmine writes for each session from the project's configuration, its tracker and its languages, and the
    Scale section of its `PRODUCT.md`, which every session gets in place of the guide on solutions."""
    sys.path.insert(0, str(PLUGIN / "hooks" / "guides"))
    import inject_languages  # noqa: PLC0415
    import inject_tracker  # noqa: PLC0415

    scale = guides_hook().scale_section(root) and guides_hook().solutions_rules(root, False)[0]
    return [line for line in (inject_tracker.linear.status(inject_tracker.project(root)), inject_languages.languages(root), scale) if line]


def shared_file(claude_file: Path) -> Path:
    """The `AGENTS.md` a `CLAUDE.md` imports: the one beside it, or beside its `.claude` folder."""
    folder = claude_file.parent
    return (folder.parent if folder.name == ".claude" else folder) / "AGENTS.md"


def import_line(claude_file: Path) -> str:
    return f"@{os.path.relpath(shared_file(claude_file), claude_file.parent)}"


def without_import(text: str, line: str) -> str:
    """The text without the lines that hold only the import `line`. One in a comment or in a code block imports nothing, and
    stays."""
    quoted_ranges = [quoted.span() for quoted in QUOTED.finditer(text)]
    kept_text, start = "", 0
    for found in re.finditer(rf"^ {{0,3}}@(?:\./)?{re.escape(line[1:])}[ \t]*(?:\n|\Z)", text, re.M):
        if not any(first <= found.start() < end for first, end in quoted_ranges):
            kept_text, start = kept_text + text[start:found.start()], found.end()
    return (kept_text + text[start:]).strip()


def text_beside_import(text: str, line: str) -> str:
    """The text of a `CLAUDE.md` beside the import `line`, or "" when the import is all it holds: a comment is no text, since
    Claude Code leaves comments out."""
    kept_text = without_import(text, line)
    return kept_text if COMMENT.sub("", kept_text).strip() else ""


def is_linked(claude_file: Path) -> bool:
    """Whether a `CLAUDE.md` and its `AGENTS.md` are one file, or the `CLAUDE.md` leads to another one: the text of a link
    lives in the file it leads to."""
    return claude_file.is_symlink() or claude_file.resolve() == shared_file(claude_file).resolve()


def own_text(claude_file: Path) -> str:
    """The text of a `CLAUDE.md` beside the import of its `AGENTS.md`, or "" when it holds none."""
    return "" if is_linked(claude_file) else text_beside_import(claude_file.read_text(encoding="utf-8"), import_line(claude_file))


def is_shared_claude_file(claude_file: Path) -> bool:
    """Whether the file, there or not yet, is a `CLAUDE.md` whose text belongs in an `AGENTS.md`: neither a link, nor a copied
    library's, nor one git ignores, nor the user's own in Claude Code's folder, which holds for every project."""
    folder = claude_file.parent.resolve()
    user_folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").resolve()
    if claude_file.name != "CLAUDE.md" or folder == user_folder or is_linked(claude_file):
        return False
    root = git_root(next(parent for parent in (folder, *folder.parents) if parent.is_dir()))
    if LIBRARY_FOLDERS & set(folder.relative_to(root).parts):
        return False
    ignored_check = ["git", "-C", str(root), "check-ignore", "-q", str(folder / claude_file.name)]
    return subprocess.run(ignored_check, capture_output=True, timeout=10).returncode != 0


def has_moved(file: Path, approved_texts: Iterable[str]) -> bool:
    """Whether the texts approved in a `CLAUDE.md` left it for its `AGENTS.md`: only the import is left."""
    return file.name == "CLAUDE.md" and not own_text(file) and any(without_import(text, import_line(file)) for text in approved_texts)


def claude_files_with_text(root: Path) -> list[Path]:
    """Each `CLAUDE.md` of the project with more than the import of its `AGENTS.md`."""
    return [root / path for path in harness_files(root) if Path(path).name == "CLAUDE.md" and own_text(root / path)]


def move_text(claude_file: Path) -> None:
    """Move the text of a `CLAUDE.md` to the end of its `AGENTS.md` and leave the import in its place."""
    moved_text, agents_file = own_text(claude_file), shared_file(claude_file)
    shared_text = agents_file.read_text(encoding="utf-8").rstrip() if agents_file.is_file() else ""
    # The new home first: a failure in between leaves the text twice, never lost.
    agents_file.write_text("\n\n".join(filter(None, (shared_text, moved_text))) + "\n", encoding="utf-8")
    claude_file.write_text(f"{import_line(claude_file)}\n", encoding="utf-8")


def move_texts(claude_files: list[Path]) -> None:
    """Move the text of each `CLAUDE.md` with its approvals and its comments, and print where it went."""
    sys.path.insert(0, str(PLUGIN / "skills" / "self-improvement" / "instructing-agents" / "scripts"))
    import approvals  # noqa: PLC0415

    for claude_file in claude_files:
        repository_root = git_root(claude_file.parent)
        agents_file = approvals.Store(repository_root).move_claude_text(claude_file)
        print(f"{claude_file.relative_to(repository_root)} -> {agents_file.relative_to(repository_root)}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine harness", description="Print the repository's harness files, or the ones to clean.")
    parser.add_argument("command", nargs="?", choices=["list", "given", "claude-md"], default="list")
    parser.add_argument("--move", type=Path, nargs="*", metavar="FILE", help="with claude-md: move the text into AGENTS.md")
    parser.add_argument("--everywhere", action="store_true", help="with claude-md: look in every project of the app's sidebar")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR")
    options = parser.parse_args(argv)
    root = git_root(options.root)
    if (options.move is not None or options.everywhere) and options.command != "claude-md":
        parser.error("--move and --everywhere go with claude-md")
    if options.move is not None and options.everywhere:
        parser.error("--move works on one project: move the files on a branch of each")
    if options.command == "given":
        print("\n".join([*map(str, given_files(root)), *(f"\n{line}" for line in given_lines(root))]))
    elif options.everywhere:
        import unmoved_text  # noqa: PLC0415

        for unmoved_file in unmoved_text.everywhere():
            print(unmoved_file)
    elif options.move is not None:
        named_files = [named_file.parent.resolve() / named_file.name for named_file in options.move]
        for named_file in named_files:
            if not named_file.is_file() or not is_shared_claude_file(named_file):
                parser.error(f"{named_file} is no CLAUDE.md with text to move")
        move_texts(list(filter(own_text, named_files)) if named_files else claude_files_with_text(root))
    elif options.command == "claude-md":
        for claude_file in claude_files_with_text(root):
            print(claude_file.relative_to(root))
    else:
        print("\n".join(harness_files(root)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
