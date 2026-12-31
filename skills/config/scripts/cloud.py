#!/usr/bin/env python3
"""Set up the Claude Code cloud environment in which a project's sessions have kulmine and the project's Linear.

    kulmine cloud brief    print the instructions for the cloud session that creates the environment: only a cloud
                           session has the tools for it, and the user approves with a button
    kulmine cloud secret   walk the user through the form that saves the Linear credential on the environment, with
                           each value on the clipboard and the secret ones hidden
    kulmine cloud test     print the instructions for the cloud session that checks the result

    --root DIR             the project (default: the current folder)
    --language CODE        the language the cloud session writes to the user in (default: the project's chat
                           language, or English when it follows the user)

The credential stays outside the sessions: Anthropic's proxy adds it to their requests for Linear's MCP server
(https://code.claude.com/docs/en/cloud-environments.md, "Add network secrets"). A cloud session can open a form for a
personal API key itself; the form for an OAuth app exists only in the environment's settings.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import NamedTuple

KULMINE = Path(__file__).resolve().parents[3]
for module_folder in ("app", "hooks", "skills/config/scripts", "skills/pages/scripts"):
    sys.path.insert(0, str(KULMINE / module_folder))
import kb  # noqa: E402
import linear  # noqa: E402
import linear_headers  # noqa: E402
import pages  # noqa: E402
import settings  # noqa: E402

ENVIRONMENTS_URL = "https://claude.ai/code"
MCP_HOST = "mcp.linear.app"
GITHUB_REMOTE = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
# The commands that put their input on the clipboard, one per system.
CLIPBOARD_COMMANDS = (["pbcopy"], ["clip"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"])

BRIEF = """Create the cloud environment `{name}` for the repository {repository}.

1. Look for an environment named `{name}`, in upper or lower case, with `get_environment`. When it exists, this session changes it with `update_environment` only if it runs in it: otherwise stop and say so.
2. When it is missing, call `create_environment` with the name `{name}`, the repository {repository}, limited network access with package managers allowed and {script}, and move this session onto it. The user approves with the button.
3. {credential}

The user acts on buttons and forms: open each one yourself instead of describing it. Write to them in the language `{language}`, in one or two sentences a message, and close with the result of each step. Start no other session and change no file of the repository.{setup}
"""
KEY_STEP = (f"Call `request_credential` with the type `bearer` for the host `{MCP_HOST}`. The user pastes their Linear key "
            "into the form it opens, never into a message.")
APP_STEP = ("Leave the Linear credential out: the user saves it in the environment's settings, in a form your tools can't "
            "open.")
NO_LINEAR_STEP = "Add no credential: the project has no Linear workspace."

TEST = """Check that this cloud session works on {repository} with kulmine. Change nothing in the repository, in its issue tracker or in the environment, and never print a credential.

{checks}

Write to the user in the language `{language}`, one line per check: it works, or the exact error.
"""
LINEAR_CHECK = ("Linear: call `GetCurrentUser` of the `mcp__linear-{workspace}__*` tools with its `organization` selected. "
                "The workspace must be `{workspace}`{author}. Then read one issue of the team {team}.")
KB_CHECK = ("Knowledge base: attach the repository {repository} as kulmine asks and find one note with `kulmine kb "
            "search`. Then `kulmine records` must print a folder inside that repository's clone.")
LINEAR_AFTER_KB = " Then call `GetCurrentUser` once more: Linear must still answer."


class NotReady(ValueError):
    """What is missing before the command can work."""


class Project(NamedTuple):
    root: Path
    repository: str
    config: dict
    tracker: dict | None
    credential: str | dict | None

    @property
    def name(self) -> str:
        return self.repository.split("/")[1]

    @property
    def has_agent_user(self) -> bool:
        """Whether the agent signs in Linear as an OAuth app, instead of with the user's personal key."""
        return isinstance(self.credential, dict)


class Step(NamedTuple):
    instruction: str
    clipboard_text: str = ""
    is_secret: bool = False


def git(folder: Path, *arguments: str) -> str:
    """The output of a git command, empty when it fails."""
    return subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=False).stdout.strip()


def github_repository(folder: Path) -> str:
    """`owner/name` of the folder's `origin` on GitHub, or ""."""
    match = GITHUB_REMOTE.search(git(folder, "remote", "get-url", "origin"))
    return match[1] if match else ""


def is_kulmine(root: Path) -> bool:
    """Whether the project is kulmine itself, which its sessions load from their own clone."""
    return linear.read_json(root / ".claude-plugin" / "plugin.json").get("name") == "kulmine"


def read_project(start: Path) -> Project:
    root = linear.project_root(start)
    repository = github_repository(root)
    if not repository:
        raise NotReady(f"{root} has no `origin` on GitHub, where a cloud session takes the code from. Run the command in the "
                       "project's folder, or name it with --root")
    if not is_kulmine(root) and not (root / "vendor" / "kulmine").is_dir():
        raise NotReady(f'{root} has no copy of kulmine in vendor/kulmine: follow "Cloud sessions" in {KULMINE / "README.md"}')
    tracker = pages.config(root)["tracker"]
    credential = linear.stored_keys().get(tracker.get("workspace")) if tracker else None
    if tracker and not credential:
        raise NotReady(f"Linear is not connected for {root}: run `kulmine linear` there first")
    return Project(root, repository, linear.read_json(root / settings.CONFIG), tracker, credential)


def connected_kb_repository() -> str:
    """The GitHub repository of the KB connected on this computer, or ""."""
    folder = kb.connected()
    return github_repository(folder) if folder else ""


def named_kb_repository(config: dict) -> str:
    """The KB's repository a project's configuration names, or ""."""
    # A project may still name the repository under `vault`, the key of older versions.
    return (config.get("kb") or config.get("vault") or {}).get("repository", "")


def needs_script(project: Project) -> bool:
    """Whether the clone of a cloud session lacks a file: git leaves one out, or the project is kulmine itself."""
    files = [str(settings.CONFIG), *([".mcp.json"] if project.tracker else [])]
    return is_kulmine(project.root) or not all(git(project.root, "ls-files", file) for file in files)


def cloud_config(project: Project) -> dict:
    """The project's configuration as a cloud session reads it: the one in git, or the one the setup script writes, which
    stays private to the user and so can name their KB."""
    if not needs_script(project):
        return project.config
    config = {key: project.config[key] for key in ("language", "tracker") if project.config.get(key)}
    repository = named_kb_repository(project.config) or connected_kb_repository()
    return {**config, "kb": {"repository": repository}} if repository else config


def setup_script(project: Project) -> str:
    """The script that writes the files git leaves out of the clone into the folder above it, where Claude Code and
    kulmine look next; "" when the clone has them all. The tools that create an environment refuse absolute paths."""
    if not needs_script(project):
        return ""
    lines = ["#!/bin/bash", "# Written by `kulmine cloud brief`.", "set -eu", f"if [ -d {project.name} ]; then",
             "mkdir -p .kulmine"]
    if is_kulmine(project.root):
        lines += ["mkdir -p ~/.claude/skills", f'ln -sfn "$PWD/{project.name}" ~/.claude/skills/kulmine']
    content_by_file = {str(settings.CONFIG): cloud_config(project)}
    if project.tracker:
        server = {"type": "http", "url": linear.MCP_URL}
        content_by_file[".mcp.json"] = {"mcpServers": {linear.server_name(project.tracker["workspace"]): server}}
    for file, content in content_by_file.items():
        lines += [f"cat > {file} <<'EOF'", json.dumps(content, indent=2, ensure_ascii=False), "EOF"]
    return "\n".join([*lines, "fi"]) + "\n"


def brief(project: Project, language: str) -> str:
    script = setup_script(project)
    credential_step = APP_STEP if project.has_agent_user else KEY_STEP if project.tracker else NO_LINEAR_STEP
    return BRIEF.format(name=project.name, repository=project.repository, language=language,
                        script="the setup script below, unchanged" if script else "no setup script",
                        credential=credential_step, setup=f"\n\n```bash\n{script}```" if script else "")


def test_brief(project: Project, language: str) -> str:
    checks = ["kulmine: did its rules reach you at the start of this session?"]
    if project.tracker:
        checks.append(LINEAR_CHECK.format(workspace=project.tracker["workspace"], team=project.tracker["team"],
                                          author=" and the user's role `app`" if project.has_agent_user else ""))
    repository = named_kb_repository(cloud_config(project))
    if repository:
        checks.append(KB_CHECK.format(repository=repository) + (LINEAR_AFTER_KB if project.tracker else ""))
    return TEST.format(repository=project.repository, language=language,
                       checks="\n".join(f"{number}. {check}" for number, check in enumerate(checks, 1)))


def missing_kb_note(project: Project) -> str:
    """The setting that would give the cloud sessions the KB connected on this computer, or "" when they have one."""
    repository = connected_kb_repository()
    if not repository or named_kb_repository(cloud_config(project)):
        return ""
    setting = json.dumps({"kb": {"repository": repository}})
    return f"the cloud sessions of {project.name} get no KB: to give them yours, add {setting} to {settings.CONFIG}, which is in git"


def steps(project: Project) -> list[Step]:
    """The form, field by field, under the labels it shows."""
    if not project.tracker:
        raise NotReady(f"{project.root} has no Linear workspace: its cloud environment needs no credential")
    if not project.has_agent_user:
        return [Step("Paste the key into the form the cloud session opened, then save it.", project.credential, True)]
    return [
        Step(f"In the browser, open the environment menu and click the settings icon beside `{project.name}`."),
        Step(f"Open Network secrets, delete an old secret for {MCP_HOST} if there is one, then press Add secret."),
        Step("Secret type: choose OAuth 2.0 client credentials."),
        Step("Client ID: paste.", project.credential["client_id"]),
        Step("Client secret: paste.", project.credential["client_secret"], True),
        Step("Token URL: paste.", linear_headers.TOKEN_URL),
        # Linear can revoke the token on the user's computer when the app asks for other scopes.
        Step("Scopes, which may be under Advanced: paste.", linear_headers.SCOPES),
        Step("Allowed websites: paste.", MCP_HOST),
        Step("Press Add: the secret appears in the list."),
    ]


def copy(text: str) -> None:
    command = next((command for command in CLIPBOARD_COMMANDS if shutil.which(command[0])), None)
    if command is None:
        raise NotReady("no clipboard command found: install wl-clipboard, xclip or xsel")
    subprocess.run(command, input=text, text=True, check=True)


def walk(project: Project) -> None:
    """Show one step at a time with its text on the clipboard. A secret leaves the clipboard when its step ends, also
    when the user stops there."""
    if not sys.stdin.isatty():
        raise NotReady("run it in a terminal: it waits for you at each field")
    form = steps(project)
    copy("")
    if project.has_agent_user:
        webbrowser.open(ENVIRONMENTS_URL)
        print(f"Opened {ENVIRONMENTS_URL} in your browser.")
    print("The text to paste at each step is already on your clipboard. Press Enter for the next step.\n")
    for number, step in enumerate(form, 1):
        copied_note = ""
        if step.clipboard_text:
            copy(step.clipboard_text)
            copied_note = "  [copied, hidden]" if step.is_secret else f"  [copied: {step.clipboard_text}]"
        try:
            input(f"{number}/{len(form)}  {step.instruction}{copied_note} ")
        finally:
            if step.is_secret:
                copy("")
    print("\nDone. Tell Claude, and Claude then checks it in a test session.")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine cloud", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("brief", "secret", "test"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--language")
    options = parser.parse_args(argv)
    try:
        project = read_project(Path(options.root).resolve())
        if options.action == "secret":
            walk(project)
            return 0
        chat_language = pages.config(project.root)["language"]["chat"]
        language = options.language or ("en" if chat_language == "adaptive" else chat_language)
        print((brief if options.action == "brief" else test_brief)(project, language), end="")
        note = missing_kb_note(project) if options.action == "brief" else ""
        if note:
            print(f"kulmine cloud: {note}", file=sys.stderr)
    except (OSError, ValueError, KeyError, EOFError, subprocess.CalledProcessError) as error:
        print(f"kulmine cloud: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print(file=sys.stderr)
        sys.exit(130)
