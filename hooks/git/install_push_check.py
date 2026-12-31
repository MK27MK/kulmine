#!/usr/bin/env python3
"""Install the check for personal data (`check_push.py`) in the `pre-push` hook of the repository.

`SessionStart`: adds a block of lines to the repository's `pre-push` hook, or writes the hook, and tells the user once. A
hook the repository already has keeps working: the block runs first, then hands the same arguments and stdin to the rest of
the script. A hook in another language, or a link to a file elsewhere, moves to `pre-push.before-kulmine`,
and the new hook ends by running it.

The hook belongs to the whole repository, its worktrees included. It finds kulmine through `plugin-path` in kulmine's
configuration folder. Each session writes that file again, because an update of the plugin changes its folder.

kulmine leaves a hook alone when git tracks its folder (`core.hooksPath` inside the repository), since the block would end in
a commit. When `core.hooksPath` names a missing folder git runs no hook at all: `kulmine privacy install`, a command of the
user, removes the setting from the repository. Each session warns the user until the check is on.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from personal_data import CONFIG_FOLDER, private_words  # noqa: E402
from repository import checkout, common_folder, git  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2]
PLUGIN_PATH = CONFIG_FOLDER / "plugin-path"
MOVED = "pre-push.before-kulmine"
SHELL = re.compile(r"#!\s*\S*?(?:/env\s+(?:-S\s+)?)?(?:/|\b)(?:ba|da|z|k)?sh\b")

START, END = "# >>> kulmine: check for personal data >>>", "# <<< kulmine: check for personal data <<<"
BLOCK = f"""\
{START}
# Stops a push that would publish personal data. Disable it on kulmine's Architecture screen.
kulmine_refs=$(cat)
kulmine_path=$(cat "${{KULMINE_CONFIG_HOME:-${{XDG_CONFIG_HOME:-$HOME/.config}}/kulmine}}/plugin-path" 2>/dev/null || :)
if [ -f "$kulmine_path/hooks/git/check_push.py" ]; then
  printf '%s\\n' "$kulmine_refs" | python3 "$kulmine_path/hooks/git/check_push.py" "$@" || exit 1
else
  echo "kulmine: this push went without its check for personal data, because kulmine moved or is gone. A new Claude Code
        session in this repository repairs the check; without kulmine, delete its lines from $0." >&2
fi
if [ -n "$kulmine_refs" ]; then
exec <<KULMINE_REFS
$kulmine_refs
KULMINE_REFS
else
exec </dev/null
fi
{END}
"""
BLOCK_IN_HOOK = re.compile(re.escape(START) + ".*?" + re.escape(END) + "\n", re.S)

INSTALLED = ("kulmine now checks each push from this repository: one that would publish personal data on a public repository "
             "stops.")
# For a user with an empty list.
ASK_FOR_NAMES = (" \"Private names\", in the setup of the web app (`kulmine open 'architecture#setup/private_words'`), takes the names of "
                 "your clients and private projects.")


class Obstacle(Exception):
    """The reason kulmine leaves the repository's hook alone, with the step for the user."""


def worktrees_of(root: Path) -> list[Path]:
    """Every checkout of the repository, the main one included."""
    return [Path(line.partition(" ")[2]) for line in (git(root, "worktree", "list", "--porcelain") or "").splitlines()
            if line.startswith("worktree ")]


def step_for_missing_folder(root: Path) -> str:
    """The step that lets git run hooks again, by the file with the `core.hooksPath` in force. `kulmine privacy install`
    changes the files of the repository alone: one that serves other repositories too is the user's to change."""
    hooks_path = (git(root, "config", "--type=path", "--get", "core.hooksPath") or "").strip()
    if any((worktree / hooks_path).is_dir() for worktree in worktrees_of(root)):
        return "Another branch has the folder: on this one, run `kulmine privacy check` before you push"
    origin = (git(root, "config", "--show-origin", "-z", "--get", "core.hooksPath") or "").partition("\0")[0]
    if not origin.startswith("file:"):
        return ("The setting comes from an environment variable, `GIT_CONFIG_PARAMETERS` or `GIT_CONFIG_COUNT`: remove it "
                "there, then run `kulmine privacy install`")
    file = root / origin.removeprefix("file:")
    repository_files = [root / (git(root, "rev-parse", "--git-path", name) or name).strip()
                        for name in ("config", "config.worktree")]
    if file.resolve() in [repository_file.resolve() for repository_file in repository_files]:
        return "Run `kulmine privacy install` in your terminal: it removes the setting and turns the check on"
    administrator = "" if os.access(file.parent, os.W_OK) else "sudo "
    return (f"Run `{administrator}git config --file {shlex.quote(str(file))} --unset-all core.hooksPath` in your terminal to "
            f"remove the setting, which holds for your other repositories too, then `kulmine privacy install`")


def hook_file(root: Path) -> Path:
    """The `pre-push` hook git runs in the checkout at `root`."""
    folder = root / (git(root, "rev-parse", "--git-path", "hooks") or ".git/hooks").strip()
    hook = folder / "pre-push"
    git_folder = common_folder(root)
    if git_folder in folder.resolve().parents:
        return hook
    if not folder.is_dir():
        raise Obstacle(f"git runs no hook here, because `core.hooksPath` names a missing folder, {folder}. "
                       f"{step_for_missing_folder(root)}")
    folder_checkout = checkout(str(folder))
    if folder_checkout and git(folder_checkout, "check-ignore", "-q", str(hook.resolve())) is None:
        raise Obstacle(f"kulmine added nothing to this repository's hooks, in {folder}, since the change would end in a "
                       f"commit. Run `kulmine privacy check` before you push")
    return hook


def forget_missing_folders(root: Path) -> None:
    """Remove `core.hooksPath` from the repository's configuration and from the one of each worktree, where it names a folder
    that every worktree lacks: a folder missing on one branch may be there on another."""
    worktrees = worktrees_of(root)
    for scope, checkouts in (("--local", [root]), ("--worktree", worktrees)):
        for folder in filter(Path.is_dir, checkouts):
            hooks_path = (git(folder, "config", scope, "--type=path", "--get", "core.hooksPath") or "").strip()
            if hooks_path and not any((worktree / hooks_path).is_dir() for worktree in worktrees):
                git(folder, "config", scope, "--unset-all", "core.hooksPath")


def with_block(script: str) -> str:
    """The shell script with the block of today, in place of an older one or after the first line."""
    if BLOCK_IN_HOOK.search(script):
        return BLOCK_IN_HOOK.sub(lambda _: BLOCK, script, count=1)
    first_line, line_break, rest = script.partition("\n")
    return f"{first_line}{line_break or chr(10)}{BLOCK}{rest}" if first_line.startswith("#!") else f"#!/bin/sh\n{BLOCK}{script}"


def write(file: Path, text: str) -> None:
    """Write the file in one step: git may read it at any moment."""
    file.parent.mkdir(parents=True, exist_ok=True)
    new_file = file.with_name(f"{file.name}.{os.getpid()}.new")
    new_file.write_bytes(text.encode("utf-8", "surrogateescape"))
    if file.name == "pre-push":
        new_file.chmod(0o755)
    new_file.replace(file)


def install(root: Path) -> bool:
    """Bring the hook of the repository around `root` up to date. True when it had no check before."""
    try:
        return update_hook(root)
    except OSError as error:
        raise Obstacle(f"kulmine could not write its check: {error}. Make that place writable for your user, then run "
                       f"`kulmine privacy install`") from error


def update_hook(root: Path) -> bool:
    if not PLUGIN_PATH.is_file() or PLUGIN_PATH.read_text(encoding="utf-8") != f"{PLUGIN}\n":
        write(PLUGIN_PATH, f"{PLUGIN}\n")
    hook = hook_file(root)
    # Git skips a non-executable hook: kulmine keeps it, still off, under another name.
    is_running = os.access(hook, os.X_OK)
    script = hook.read_bytes().decode("utf-8", "surrogateescape") if is_running else ""
    is_shell_script = SHELL.match(script) or not (script.startswith("#!") or "\0" in script)
    if is_running and (hook.is_symlink() or not is_shell_script):
        moved = hook.with_name(MOVED)
        if moved.exists():
            raise Obstacle(f"another program wrote {hook} beside {moved.name}, so kulmine added nothing. Merge the two and run "
                           f"`kulmine privacy install`")
        hook.replace(moved)
        script = f'#!/bin/sh\nexec "$(dirname "$0")/{MOVED}" "$@"\n'
    elif hook.exists() and not is_running:
        hook.replace(hook.with_name("pre-push.disabled"))
    updated_script = with_block(script)
    if updated_script != script:
        write(hook, updated_script)
    return START not in script


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    root = checkout(event.get("cwd") or os.getcwd())
    if root is None:
        return
    try:
        message = INSTALLED + ("" if private_words() else ASK_FOR_NAMES) if install(root) else None
    except Obstacle as obstacle:
        reason = str(obstacle)
        message = (f"kulmine: your pushes from this repository go without a check for personal data. {reason[0].upper()}"
                   f"{reason[1:]}. To do without the check, disable it on the Architecture screen (`kulmine open 'architecture#issue-tracking-and-git'`).")
    if message:
        print(json.dumps({"systemMessage": message}))


if __name__ == "__main__":
    main()
