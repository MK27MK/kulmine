#!/usr/bin/env python3
"""Keep the agent out of the user's branch of the KB: the user writes every note there, because writing it is
how they learn, and the agent writes in its own branch, in the AI copy beside the KB.

`PreToolUse` on `Edit|Write|NotebookEdit|Bash`: denies an edit of a file inside the connected KB, and a shell
command that writes, copies or moves a file there (as `hooks/shell.py` reads it). The reason sends the agent to its
own branch, and to a page for a note the user would learn by writing. It denies too a `git` command that changes the
KB's history (a commit, a merge, a reset), run there with `-C` or after `cd`, and `kulmine kb ids`, which writes an id
in every note of the user: they start it from the KB screen, where they also copy the agent's changes into their KB.
Silent with no KB connected.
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
import kb  # noqa: E402

DENY = ("kulmine: KB019 {name} is in the user's branch of the KB, which only the user writes. Write in your own branch "
        "instead: `kulmine kb ai path` brings in the user's latest notes and prints the AI copy's folder, where you "
        "index, lint, refactor and add notes freely, one commit per change. A note the user would learn by writing "
        "goes in the `kulmine-terms` block of a page (`kulmine:self-improvement`), where the user edits and saves it.")


DENY_HISTORY = ("kulmine: KB019 `{command}` changes the history of the user's branch of the KB, which only the user "
                "writes. Commit in your own branch instead, in the AI copy (`kulmine kb ai path` prints its folder); "
                "the user copies a change of yours into the KB from the KB screen.")
# The git subcommands that move a branch other than the checked-out one.
REF_WRITES = frozenset({"update-ref", "branch", "push", "fetch"})
# The refs the agent moves: its own branch, and the last commits a maintenance run checked and read for skill notes
# (`skills/self-improvement/kb/upkeep.md`).
AGENT_REFS = frozenset({f"refs/heads/{ai_copy.AI_BRANCH}", "refs/kulmine/maintenance", "refs/kulmine/skill-notes"})
BRANCH_MOVING_FLAGS = frozenset({"-f", "-d", "-D", "-m", "-M", "-c", "-C", "--force", "--delete", "--move", "--copy"})


def touches_user_branch(arguments: list[str]) -> bool:
    """Whether a ref-moving git command names a target other than the agent's `ai` branch: a ref, a remote or a
    refspec's destination. A `branch` call counts only with a flag that moves, deletes or copies a branch, and
    `update-ref` moves its first argument alone: the ones after it are the commits it reads."""
    if "update-ref" in arguments and "-m" in arguments:
        # The reason for the reflog, which is no target.
        reason_at = arguments.index("-m") + 1
        arguments = arguments[:reason_at] + arguments[reason_at + 1:]
    positional_arguments = [argument for argument in arguments if not argument.startswith("-")]
    subcommand, targets = positional_arguments[0], positional_arguments[1:]
    if subcommand == "update-ref":
        # Without a ref on the command line (`--stdin`), it may move any.
        return not targets or targets[0] not in AGENT_REFS
    other_targets = [target for target in targets
                     if target.split(":")[-1].removeprefix("refs/heads/") not in (ai_copy.AI_BRANCH, ".")]
    if subcommand == "branch":
        return bool(BRANCH_MOVING_FLAGS & set(arguments)) and bool(other_targets)
    return bool(other_targets)


# The git subcommands that change a repository's history, index or checked-out files.
GIT_WRITES = frozenset("""add am apply checkout cherry-pick clean commit merge mv pull rebase reset restore revert rm
stash switch tag""".split())


def history_change(command: str, cwd: Path, kb_folder: Path) -> str:
    """The first step of the command that changes the KB's git history: a `git` write run in the KB (`-C` or a
    `cd` before it), or `kulmine kb ids`; "" when there is none."""
    for step in shell.steps_from(command, str(cwd)):
        if step.program == "git":
            repository, arguments = Path(step.folder), step.arguments
            while len(arguments) >= 2 and arguments[0] == "-C":
                repository = Path(shell.placed(arguments[1], str(repository)))
                arguments = arguments[2:]
            subcommand = next((argument for argument in arguments if not argument.startswith("-")), "")
            in_kb = repository.resolve().is_relative_to(kb_folder)
            # The AI copy shares the KB's repository: from there, these move any branch, the user's too.
            in_shared_repository = in_kb or repository.resolve().is_relative_to(ai_copy.copy_path(kb_folder))
            if (subcommand in GIT_WRITES and in_kb
                    or subcommand in REF_WRITES and in_shared_repository and touches_user_branch(arguments)):
                return " ".join(["git", *step.arguments[:5]])
        elif step.program == "kulmine" and step.arguments[:2] == ["kb", "ids"]:
            return "kulmine kb ids"
    return ""


def touched_paths(tool_name: str, tool_input: dict, cwd: Path) -> list[Path]:
    """The files the call writes, copies onto or moves away, resolved against `cwd`."""
    if tool_name != "Bash":
        return [cwd / Path(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))]
    command = str(tool_input.get("command") or "")
    paths = shell.written_paths(command, str(cwd))
    for sources, destination in shell.copies(command, str(cwd)):
        paths += [*sources, destination]
    return [Path(path) for path in paths]


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if connected_kb is None:
        return
    kb_folder = connected_kb.resolve()
    cwd = Path(payload.get("cwd") or os.getcwd())
    if payload.get("tool_name") == "Bash":
        changing_step = history_change(str((payload.get("tool_input") or {}).get("command") or ""), cwd, kb_folder)
        if changing_step:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY_HISTORY.format(command=changing_step),
            }}, ensure_ascii=False))
            return
    for path in touched_paths(str(payload.get("tool_name") or ""), payload.get("tool_input") or {}, cwd):
        if str(path) != str(cwd) and path.resolve().is_relative_to(kb_folder):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY.format(name=path.name),
            }}, ensure_ascii=False))
            return


if __name__ == "__main__":
    main()
