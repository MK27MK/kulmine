#!/usr/bin/env python3
"""Deny a shell command that writes or publishes text past kulmine's writing checks and judges.

`PreToolUse` on `Bash`: denies a command that writes a prose or code file of the project (a redirect, `tee`,
`sed -i`, `perl -i`, or a `cp` or `mv` from outside the project, as `hooks/shell.py` reads them): the agent writes it
with Edit or Write instead, where `check_written_text.py` and the edit judge read it. The project is the checkout around
the session's folder. Files outside it, such as a scratchpad, stay free, and so do a path with a variable only the run can
tell and the `kulmine:verifier` agent, which has no file tools. It also denies a `git commit`, `gh pr|issue` or `gh api`
text in a form the judges' `if` conditions miss (`unjudged_publishing`), and a commit, pull request or issue text with an
em dash.
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "verify"))
import shell  # noqa: E402
from check_written_text import CODE_SUFFIXES, PROSE  # noqa: E402
from code_snapshot import CODE_SUFFIXES as VERIFY_CODE_SUFFIXES  # noqa: E402
from repository import checkout, is_scratch  # noqa: E402

# The verifier has no file tools and writes only throwaway test pages, never text for the user.
VERIFIER = "kulmine:verifier"
GIT_PUBLISHING = {"commit", "merge", "tag"}
GH_PUBLISHING = {"pr", "issue", "release"}
# The options that read a commit, tag, pull request, issue or release text from a file.
FILE_OPTIONS = {"git": {"-F", "--file", "-t", "--template"}, "gh": {"-F", "--body-file", "--notes-file"}}
XARGS_PUBLISHING = re.compile(r"\bxargs\b[^|;&\n]*\b(?:git[ \t]+(?:commit|merge|tag)|gh[ \t]+(?:pr|issue|release))\b")
# The files a shell command may not write in the project: prose and every code file `hooks/verify` counts, whose
# text would otherwise skip the edit checks and the judges.
SHELL_CHECKED = PROSE | CODE_SUFFIXES | VERIFY_CODE_SUFFIXES | {".mdx", ".rst"}
EM_DASH_REASON = ("kulmine: TEXT014 The text this command publishes uses an em dash (don't use em dashes). Rewrite it, then "
                  "run the command again, without mentioning this check.")
PUBLISH_REASON = ("kulmine: SHELL001 This command publishes text in a form the judges do not read ({form}). Run it as "
                  "`git commit -m \"…\"`, `gh pr …` or `gh issue …` with the text inline, from the project folder.")
SHELL_REASON = ("kulmine: SHELL001 This command writes {names} with the shell, where kulmine cannot check the text. Write "
                "it with Edit or Write instead.")


def is_inside(path: Path, project: Path) -> bool:
    """Whether the path is surely in the project: a `$` in it is a variable only the run can tell."""
    return path.is_relative_to(project) and "$" not in str(path.relative_to(project))


def shell_written_files(command: str, cwd: Path, project: Path) -> list[Path]:
    """The project's prose and code files the command writes."""
    written_paths = [Path(os.path.realpath(path)) for path in shell.written_paths(command, str(cwd))]
    return [path for path in written_paths if path.suffix.lower() in SHELL_CHECKED and is_inside(path, project)]


def shell_copied_files(command: str, cwd: Path, project: Path) -> list[Path]:
    """The project's prose and code files a `cp` or `mv` fills from outside the project, where no check saw the text, and
    the folders it fills with throwaway ones. A pattern such as `*.py` counts once."""
    copied_files = []
    for sources, destination in shell.copies(command, str(cwd)):
        target = Path(os.path.realpath(destination))
        for source in (source for source in sources if "$" not in source):
            for origin in (Path(os.path.realpath(match)) for match in glob.glob(source) or [source]):
                path = target / origin.name if target.is_dir() else target
                if is_inside(path, project) and not origin.is_relative_to(project) and brings_text(origin, path, cwd):
                    copied_files.append(path)
                    break
    return copied_files


def brings_text(origin: Path, path: Path, cwd: Path) -> bool:
    """Whether a copy of `origin` to `path` brings prose or code no check saw: a file of its own, or the ones in a throwaway
    folder."""
    if origin.is_dir():
        return is_scratch(str(origin / "file"), cwd) and any(
            file.suffix.lower() in SHELL_CHECKED for file in origin.rglob("*"))
    return path.suffix.lower() in SHELL_CHECKED


def is_built(word: str, command: str) -> bool:
    """Whether a word's text comes from a command the judges cannot run. A heredoc (`$(cat <<'EOF' … EOF)`) keeps the
    text inline, where the judges read it, and so does a sign the shell leaves as written, in single quotes or escaped."""
    live_command = shell.without_literals(command)
    return "<<" not in word and any(sign in word and sign in live_command for sign in ("$(", "`"))


def is_publishing(words: list[str]) -> bool:
    """Whether the command publishes text: a `git commit`, `merge` or `tag`, a `gh pr`, `gh issue` or `gh release`."""
    program = Path(words[0]).name
    return (program == "git" and bool(GIT_PUBLISHING & set(words))
            or program == "gh" and bool(GH_PUBLISHING & set(words)))


def published_em_dash(command: str) -> bool:
    """Whether a commit message or a pull request or issue text in the command has an em dash."""
    for words in shell.invocations(command):
        if is_publishing(words):
            if any("\u2014" in word for word in words[1:]):
                return True
    return False


def unjudged_publishing(command: str) -> str | None:
    """A commit, tag, merge, pull request, issue or release text the judges' `if` conditions miss: options between the
    program and its subcommand, a text read from a file or built by a command, fed by `xargs` or run in a nested shell,
    or a GitHub text sent through `gh api` or `curl`."""
    for step in shell.steps(command):
        if step and (Path(step[0]).name == "env" or "/" in step[0]) and is_publishing(shell.split_redirects(step)[0] or [""]):
            return "`env` or a program path before the command"
    if XARGS_PUBLISHING.search(command):
        return "a commit or GitHub text fed by `xargs`"
    for script in shell.nested_scripts(command):
        if any(is_publishing(words) for words in shell.invocations(script)):
            return "a commit or GitHub text run inside a nested shell"
    for words in shell.invocations(command):
        program = Path(words[0]).name
        if not is_publishing(words):
            pass
        elif len(words) > 2 and words[1].startswith("-"):
            return f"`{program}` options before the subcommand"
        elif any(word in FILE_OPTIONS[program] or word.startswith(tuple(f"{option}=" for option in FILE_OPTIONS[program]))
                 for word in words[2:]):
            return "a text read from a file"
        elif any(is_built(word, command) for word in words[2:]):
            return "a text built by a command"
        if program == "curl" and any("api.github.com" in word for word in words) and any(
                word in {"-d", "--data", "--data-raw", "--data-binary", "-F", "--form", "-T"} or word.startswith(
                    ("--data", "-d")) for word in words[1:]):
            return "a GitHub text sent through `curl`"
        if program == "gh" and words[1:3] == ["api", "graphql"] and "mutation" in " ".join(words):
            return "a GitHub mutation sent through `gh api graphql`"
        if program == "gh" and len(words) > 1 and words[1] == "api" and any(
                re.search(r"(^|/)(issues|pulls|comments|releases)(/|$)", word) for word in words[2:]) and any(
                word in {"-f", "-F", "--field", "--raw-field", "--input"} for word in words):
            return "an issue, pull request or comment sent through `gh api`"
    return None


def deny_reason(command: str, cwd: Path) -> str | None:
    """The reason to deny the command, or None when it writes and publishes only what the checks see."""
    project = checkout(str(cwd)) or cwd
    files = shell_written_files(command, cwd, project) + shell_copied_files(command, cwd, project)
    if files:
        return SHELL_REASON.format(names=", ".join(f"`{os.path.relpath(path, cwd)}`" for path in dict.fromkeys(files)))
    hidden_form = unjudged_publishing(command)
    if hidden_form:
        return PUBLISH_REASON.format(form=hidden_form)
    return EM_DASH_REASON if published_em_dash(command) else None


def main() -> None:
    try:
        event = json.load(sys.stdin)
        tool_input = event.get("tool_input") or {}
    except (ValueError, AttributeError):
        return
    if event.get("agent_type") == VERIFIER:
        return
    cwd = Path(os.path.realpath(event.get("cwd") or os.getcwd()))
    reason = deny_reason(str(tool_input.get("command") or ""), cwd)
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
