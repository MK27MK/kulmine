#!/usr/bin/env python3
"""Keep the agent out of the user's branch of the Obsidian vault: the user writes every note there, because writing it is
how they learn, and the agent writes in its own branch, in the AI copy beside the vault.

`PreToolUse` on `Edit|Write|NotebookEdit|Bash`: denies an edit of a file inside the connected vault, and a shell
command that writes, copies or moves a file there (as `hooks/shell.py` reads it). The reason sends the agent to its
own branch, and to a page for a note the user would learn by writing. It denies too a `git` command that changes the
vault's history (a commit, a merge, a reset), run there with `-C` or after `cd`, and `kulmine vault ai merge` or
`revert`, which copy the agent's changes into the vault: the user takes those from the Context screen. Silent with no
vault connected.
"""

import json
import os
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(HOOKS.parent / "app"))
import ai_copy  # noqa: E402
import shell  # noqa: E402
import vault  # noqa: E402

DENY = ("{name} is in the user's branch of the Obsidian vault, which only the user writes. Write in your own branch "
        "instead: `kulmine vault ai path` brings in the user's latest notes and prints the AI copy's folder, where you "
        "index, lint, refactor and add notes freely, one commit per change. A note the user would learn by writing "
        "goes in the `kulmine-terms` block of a page (`kulmine:self-improvement`), where the user edits and saves it.")


DENY_HISTORY = ("`{command}` changes the history of the user's branch of the Obsidian vault, which only the user "
                "writes. Commit in your own branch instead, in the AI copy (`kulmine vault ai path` prints its folder); "
                "the user copies a change of yours into the vault from the Context screen.")
# The git subcommands that move a branch other than the checked-out one.
REF_WRITES = frozenset({"update-ref", "branch", "push", "fetch"})


BRANCH_MOVING_FLAGS = frozenset({"-f", "-d", "-D", "-m", "-M", "-c", "-C", "--force", "--delete", "--move", "--copy"})


def touches_user_branch(arguments: list[str]) -> bool:
    """Whether a ref-moving git command names a target other than the agent's `ai` branch: a ref, a remote or a
    refspec's destination. A `branch` call counts only with a flag that moves, deletes or copies a branch."""
    positional_arguments = [argument for argument in arguments if not argument.startswith("-")]
    subcommand, targets = positional_arguments[0], positional_arguments[1:]
    other_targets = [target for target in targets
                     if target.split(":")[-1].removeprefix("refs/heads/") not in (ai_copy.AI_BRANCH, ".")]
    if subcommand == "branch":
        return bool(BRANCH_MOVING_FLAGS & set(arguments)) and bool(other_targets)
    return bool(other_targets)


# The git subcommands that change a repository's history, index or checked-out files.
GIT_WRITES = frozenset("""add am apply checkout cherry-pick clean commit merge mv pull rebase reset restore revert rm
stash switch tag""".split())


def history_change(command: str, cwd: Path, vault_folder: Path) -> str:
    """The first step of the command that changes the vault's git history: a `git` write run in the vault (`-C` or a
    `cd` before it), or `kulmine vault ai merge` or `revert`; "" when there is none."""
    working_folder = cwd
    for words in shell.invocations(command):
        program = Path(words[0]).name
        if program == "cd" and len(words) > 1:
            working_folder = (working_folder / Path(words[1]).expanduser()).resolve()
        elif program == "git":
            repository, arguments = working_folder, words[1:]
            while len(arguments) >= 2 and arguments[0] == "-C":
                repository = (repository / Path(arguments[1]).expanduser()).resolve()
                arguments = arguments[2:]
            subcommand = next((argument for argument in arguments if not argument.startswith("-")), "")
            in_vault = repository.resolve().is_relative_to(vault_folder)
            # The AI copy shares the vault's repository: from there, these move any branch, the user's too.
            in_shared_repository = in_vault or repository.resolve().is_relative_to(ai_copy.copy_path(vault_folder))
            if (subcommand in GIT_WRITES and in_vault
                    or subcommand in REF_WRITES and in_shared_repository and touches_user_branch(arguments)):
                return " ".join(words[:6])
        elif program == "kulmine" and words[1:3] == ["vault", "ai"] and words[3:4] in (["merge"], ["revert"]):
            return " ".join(words[:4])
    return ""


def touched_paths(tool_name: str, tool_input: dict, cwd: Path) -> list[Path]:
    """The files the call writes, copies onto or moves away, resolved against `cwd`."""
    if tool_name != "Bash":
        return [cwd / Path(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))]
    command = str(tool_input.get("command") or "")
    names = shell.written_paths(command, str(cwd))
    for sources, destination in shell.copies(command):
        names += [*sources, destination]
    return [cwd / Path(name).expanduser() for name in names]


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_vault = vault.connected()
    if connected_vault is None:
        return
    vault_folder = connected_vault.resolve()
    cwd = Path(payload.get("cwd") or os.getcwd())
    if payload.get("tool_name") == "Bash":
        changing_step = history_change(str((payload.get("tool_input") or {}).get("command") or ""), cwd, vault_folder)
        if changing_step:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY_HISTORY.format(command=changing_step),
            }}, ensure_ascii=False))
            return
    for path in touched_paths(str(payload.get("tool_name") or ""), payload.get("tool_input") or {}, cwd):
        if str(path) != str(cwd) and path.resolve().is_relative_to(vault_folder):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY.format(name=path.name),
            }}, ensure_ascii=False))
            return


if __name__ == "__main__":
    main()
