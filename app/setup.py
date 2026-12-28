#!/usr/bin/env python3
"""The parts of kulmine a user sets up, and the state of each in the open project.

    kulmine setup [--json | --all] [--root DIR]    print the parts, the state of each and the next one to set up
    kulmine setup skip PART [--root DIR]           stop proposing a part
    kulmine setup restore PART [--root DIR]        propose it again

`PARTS` is the one list: the terminal prints it, and every other place that guides the user reads it with `snapshot`. The
state of a part comes from the files and the credentials themselves, so it is right also after a change made by hand or in
another program. The list never asks a service: a credential that Linear revoked still counts as there.

A file the agent wrote is ready once the user has answered the questions in it and approved its text. The next part waits
for the answers and never for the approval.

A part belongs to the project, whose files are in git for everyone who works on it, or to the user, who has it on this
computer alone. The only thing to save is a skipped part, in the place the part belongs to: `setup.skipped` in the project's
`.kulmine/config.json`, or in the user's `~/.config/kulmine/config.json`. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from collections.abc import Callable
from functools import cached_property
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

PLUGIN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("app", "hooks", "hooks/verify", "skills/context-review/scripts",
                                                    "skills/issue-tracking/scripts", "skills/pages/scripts")]
import kb  # noqa: E402
import repository  # noqa: E402
import settings  # noqa: E402

# The owners of a part.
PROJECT, USER = "project", "user"
# The user carries out the actions with a choice or a sign-in, and the agent all the others.
AGENT = "agent"
# A written part is a file that waits for the user's answers or approval.
READY, WRITTEN, MISSING, SKIPPED, NOT_NEEDED = "ready", "written", "missing", "skipped", "not needed"
GLOSSARY = "GLOSSARY.md"
# The files a user interface is made of, as git pathspecs. A copied library and the docs have their own.
INTERFACE_FILES = (*(f"*.{suffix}" for suffix in ("html", "css", "scss", "less", "tsx", "jsx", "vue", "svelte", "astro",
                                                  "storyboard", "xib", "xaml", "qml")), "*.xcassets/*",
                   ":!.kulmine/", ":!vendor/", ":!docs/")
MAINTENANCE_SKILL = "skills/maintenance/SKILL.md"
# The names of the languages a project is likely to choose, by their ISO 639-1 code. Any other shows its code.
LANGUAGE_BY_CODE = {"de": "German", "en": "English", "es": "Spanish", "fr": "French", "it": "Italian", "ja": "Japanese",
                    "nl": "Dutch", "pl": "Polish", "pt": "Portuguese", "zh": "Chinese"}


class Invalid(ValueError):
    """A part the list lacks, or a folder without a project."""


class State(NamedTuple):
    status: str
    # One phrase on the state: the folder, the workspace, the file that is missing.
    detail: str
    n_of_open_questions: int = 0
    # The sections or the terms of the part's file no person approved.
    n_of_unapproved: int = 0
    is_skipped: bool = False


class Action(NamedTuple):
    # The words of the button and of the request to the agent.
    words: str
    actor: str
    # The address in the web app where the user does it, beside asking the agent.
    screen: str = ""


class Project:
    """The project around a folder. A worktree may lack the files git leaves out and the ones added on another branch, so
    they count as there when the main checkout has them."""

    def __init__(self, folder: Path) -> None:
        checkout = repository.checkout(str(folder))
        if checkout is None:
            raise Invalid(f"{folder} is not in a git repository: run the command in the project's folder")
        self.root = checkout
        self.main = repository.main_checkout(str(checkout)) or checkout

    @cached_property
    def config(self) -> dict:
        return settings.read_config(self.root)

    @cached_property
    def languages(self) -> dict[str, str]:
        import pages  # noqa: PLC0415

        return pages.languages(self.config.get("language"), self.main / settings.CONFIG)

    @cached_property
    def tracker(self) -> dict:
        """The project's Linear team and workspace, or an empty dictionary."""
        tracker = self.config.get("tracker")
        return tracker if isinstance(tracker, dict) and tracker.get("kind") == "linear" else {}

    def holder_of(self, file: str) -> Path | None:
        """The checkout that has the file: the open one, or else the main one."""
        return next((root for root in (self.root, self.main) if (root / file).is_file()), None)

    def has_interface(self) -> bool:
        return bool(repository.git(self.root, "ls-files", "-co", "--exclude-standard", "--", *INTERFACE_FILES))


# ---------------------------------------------------------------------------------------------------------------------
# The state of each part.

def file_state(project: Project, file: str, detail_without_file: str = "") -> State:
    """The state of a part that is one markdown file: the agent writes it, and the user answers its questions and approves it."""
    import approvals  # noqa: PLC0415

    root = project.holder_of(file)
    if root is None:
        return State(MISSING, detail_without_file or f"No {file} yet")
    n_of_open_questions = len(approvals.open_questions((root / file).read_text(encoding="utf-8", errors="replace")))
    n_of_unapproved = sum(part["status"] != "approved" for part in approvals.Store(root).review_status(file))
    return State(WRITTEN if n_of_open_questions or n_of_unapproved else READY, file, n_of_open_questions, n_of_unapproved)


def product_state(project: Project) -> State:
    return file_state(project, "PRODUCT.md")


def design_state(project: Project) -> State:
    if project.holder_of("DESIGN.md") is None and not project.has_interface():
        return State(NOT_NEEDED, "The project has no interface")
    return file_state(project, "DESIGN.md")


def security_state(project: Project) -> State:
    return file_state(project, "SECURITY.md")


def glossary_state(project: Project) -> State:
    return file_state(project, GLOSSARY)


def verify_state(project: Project) -> State:
    import verify_skill  # noqa: PLC0415

    if not settings.is_on("verification", project.root):
        return State(NOT_NEEDED, "The verifier is off in this project")
    return file_state(project, verify_skill.SKILL.as_posix(), "The verifier looks for the app's start command at each check")


def linear_state(project: Project) -> State:
    import linear  # noqa: PLC0415

    if not project.tracker:
        return State(MISSING, "No workspace yet")
    team, workspace = project.tracker.get("team"), project.tracker.get("workspace")
    if not workspace:
        return State(MISSING, f"Team {team} has no workspace yet")
    servers = linear.read_json(linear.project_root(project.root) / ".mcp.json").get("mcpServers") or {}
    if linear.server_name(workspace) not in servers:
        return State(MISSING, f"The project's .mcp.json lacks the server {linear.server_name(workspace)}")
    return State(READY, f"Workspace {workspace}, team {team}")


def linear_sign_in_state(project: Project) -> State:
    import linear  # noqa: PLC0415

    workspace = project.tracker.get("workspace")
    if not workspace:
        return State(NOT_NEEDED, "Connecting Linear includes the sign-in")
    credential = linear.stored_keys().get(workspace)
    if not credential:
        return State(MISSING, f"This computer has no access to the workspace {workspace}")
    # An OAuth app is a user of its own in Linear, and a personal key is the person.
    return State(READY, f"In {workspace} the agent writes as {'its own user' if isinstance(credential, dict) else 'you'}")


def languages_state(project: Project) -> State:
    name_by_code = {**LANGUAGE_BY_CODE, "adaptive": "the language you write in"}
    issues, work, chat = (name_by_code.get(project.languages[use], project.languages[use]) for use in ("tracker", "work", "chat"))
    return State(READY, f"Issues in {issues}, code and commits in {work}, chat in {chat}")


def cloud_state(project: Project) -> State:
    if "github.com" not in (repository.git(project.root, "remote", "get-url", "origin") or ""):
        return State(NOT_NEEDED, "Cloud sessions take the code from GitHub, and this project is not there")
    if (project.root / ".claude-plugin" / "plugin.json").is_file():
        return State(NOT_NEEDED, "The sessions of a plugin load it from their own clone")
    if (project.root / "vendor" / "kulmine").is_dir():
        return State(READY, "The project has its copy of kulmine in vendor/kulmine")
    return State(MISSING, "The sessions on claude.ai/code run without kulmine")


def kb_state(project: Project) -> State:
    folder = kb.connected()
    if folder is None:
        return State(MISSING, "No folder of notes connected")
    return State(READY, f"{folder}, {counted(len(kb.notes(folder)), 'note')}")


def private_folders_state(project: Project) -> State:
    folder = kb.connected()
    if folder is None:
        return State(NOT_NEEDED, "No KB connected")
    return State(READY, ", ".join(kb.excluded(folder)) or "None: the agent can read every note")


def kb_backup_state(project: Project) -> State:
    import ai_copy  # noqa: PLC0415
    import kb_backup  # noqa: PLC0415

    folder = kb.connected()
    if folder is None:
        return State(NOT_NEEDED, "No KB connected")
    if not ai_copy.is_repository(folder):
        return State(MISSING, "The folder of your notes is not under git")
    backup = kb_backup.backup_state(folder)
    if not backup["minutes"]:
        return State(MISSING, "Off")
    if backup["error"]:
        return State(MISSING, f"The last backup failed: {backup['error']}")
    if not backup["has_remote"]:
        return State(MISSING, "The commits stay on this computer: the notes have no repository on GitHub")
    return State(READY, f"Every {counted(backup['minutes'], 'minute')}, to GitHub")


def maintenance_state(project: Project) -> State:
    """A task's file stays on the disk after the user deletes the task in the Claude app, which keeps the schedule to itself:
    the date of the last run tells the user of a task that stopped."""
    configuration_folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    task_texts = (file.read_text(encoding="utf-8", errors="replace")
                  for file in configuration_folder.glob("scheduled-tasks/*/SKILL.md"))
    if not any(MAINTENANCE_SKILL in text and f"`{project.main}`" in text for text in task_texts):
        return State(MISSING, "It runs only when you type /kulmine:maintenance")
    checked_commit = repository.common_folder(project.root) / "refs" / "kulmine" / "maintenance"
    if not checked_commit.is_file():
        return State(READY, "Scheduled, no run yet")
    return State(READY, f"Last run on {datetime.date.fromtimestamp(checked_commit.stat().st_mtime).isoformat()}")


# ---------------------------------------------------------------------------------------------------------------------
# The list.

class Part(NamedTuple):
    key: str
    owner: str
    name: str
    # The gain for the user, in one sentence that starts with a verb.
    benefit: str
    # The action that sets the part up, as in `Action`.
    actor: str
    action: str
    find_state: Callable[[Project], State]
    screen: str = ""
    # Whether kulmine proposes the part at the start. The user meets the others in the list, or when they would help.
    is_first: bool = False
    # Whether a part of the user's differs from project to project.
    is_per_project: bool = False


# In the order to set them up: the ones the agent prepares alone come first, so the user has a gain before the first choice.
PARTS = (
    Part("product", PROJECT, "Product direction",
         "Starts every session from your vision, your priorities and the amount to build ahead of growth.",
         AGENT, "Write PRODUCT.md", product_state, is_first=True),
    Part("design", PROJECT, "Design rules",
         "Keeps each new screen in your visual identity and your interface rules.",
         AGENT, "Write DESIGN.md", design_state, is_first=True),
    Part("verify", PROJECT, "Verify skill",
         "Gives the verifier, the agent that tries each code change before you see it, the steps to start and use your app.",
         AGENT, "Create the verify skill", verify_state, is_first=True),
    Part("kb", USER, "Knowledge base (KB)",
         "Hands the agent your own notes on the subject of each message.",
         USER, "Choose your notes folder", kb_state, screen="/kb", is_first=True),
    Part("linear", PROJECT, "Linear",
         "Gives each piece of work an issue with its state, its page and its result.",
         USER, "Connect Linear", linear_state, is_first=True),
    Part("linear_sign_in", USER, "Linear sign-in",
         "Lets the agent read and write the issues of this project.",
         USER, "Sign in to Linear", linear_sign_in_state, is_first=True, is_per_project=True),
    Part("languages", PROJECT, "Languages",
         "Sets the language of the issues, of the committed text and of the chat.",
         USER, "Change the languages", languages_state),
    Part("security", PROJECT, "Threat model",
         "Tells the agent which attacks to protect against and which risks you accept.",
         AGENT, "Write SECURITY.md", security_state),
    Part("glossary", PROJECT, "Glossary",
         "Gives each thing in the project one name, in the code and in the chat.",
         AGENT, "Write GLOSSARY.md", glossary_state),
    Part("cloud", PROJECT, "Cloud sessions",
         "Brings kulmine to the sessions you open on claude.ai/code.",
         AGENT, "Set up cloud sessions", cloud_state),
    Part("private_folders", USER, "Private folders",
         "Keeps the folders you choose, such as a diary, out of every session.",
         USER, "Choose private folders", private_folders_state, screen="/kb"),
    Part("kb_backup", USER, "KB backup",
         "Commits your notes at regular intervals and sends them to GitHub.",
         USER, "Turn on the backup", kb_backup_state, screen="/kb"),
    Part("maintenance", USER, "Scheduled maintenance",
         "Keeps docs, instructions and issues true to the code, every two days.",
         AGENT, "Schedule maintenance", maintenance_state, is_per_project=True),
)
PART_BY_KEY = {part.key: part for part in PARTS}


def state_of(part: Part, project: Project, skipped_keys: set[str]) -> State:
    if part.owner == USER and settings.is_cloud_session():
        return State(NOT_NEEDED, "It is on your computer, out of a cloud session's reach")
    state = part.find_state(project)._replace(is_skipped=part.key in skipped_keys)
    return state._replace(status=SKIPPED) if state.is_skipped and state.status == MISSING else state


def states(project: Project) -> dict[str, State]:
    """The state of every part, in the order of `PARTS`."""
    skipped_keys = skipped_parts(project)
    return {part.key: state_of(part, project, skipped_keys) for part in PARTS}


def next_part(state_by_key: dict[str, State]) -> Part | None:
    """The part to propose now, or None when the first ones are set up or skipped."""
    def is_left(state: State) -> bool:
        return not state.is_skipped and (state.status == MISSING or state.n_of_open_questions > 0)

    return next((part for part in PARTS if part.is_first and is_left(state_by_key[part.key])), None)


def waiting_items(state: State) -> str:
    """What a written part waits for, counted: the user answers the questions first, because an answer changes the text."""
    if state.n_of_open_questions:
        return counted(state.n_of_open_questions, "question")
    return counted(state.n_of_unapproved, "term" if state.detail == GLOSSARY else "section")


def action_of(part: Part, state: State) -> Action:
    """The action the part needs now: the one that sets it up, or the user's on the text the agent wrote."""
    if state.status != WRITTEN:
        return Action(part.action, part.actor, part.screen)
    if state.n_of_open_questions:
        return Action(f"Answer {waiting_items(state)} in {state.detail}", USER)
    return Action(f"Review {waiting_items(state)} of {state.detail}", USER, f"/context#{quote(state.detail)}")


def snapshot(project: Project) -> dict:
    """The parts with their states, for the places that guide the user."""
    state_by_key = states(project)
    proposed_part = next_part(state_by_key)
    return {"project": project.main.name, "next": proposed_part.key if proposed_part else None, "parts": [
        {"key": part.key, "owner": part.owner, "name": part.name, "benefit": part.benefit, "is_first": part.is_first,
         "action": action_of(part, state_by_key[part.key])._asdict(), **state_by_key[part.key]._asdict()}
        for part in PARTS]}


# ---------------------------------------------------------------------------------------------------------------------
# The skipped parts.

def config_of(part: Part, project: Project) -> dict:
    """The configuration of the part's owner."""
    return project.config if part.owner == PROJECT else kb.read_config()


def path_to_skipped(part: Part, project: Project) -> tuple[str, ...]:
    """The keys that lead, in the configuration of the part's owner, to the list the part is in when skipped."""
    return ("setup", "skipped_by_project", str(project.main)) if part.is_per_project else ("setup", "skipped")


def skipped_in(config: dict, path: tuple[str, ...]) -> list[str]:
    found = config
    for key in path:
        found = found.get(key) if isinstance(found, dict) else None
    return [key for key in found if isinstance(key, str)] if isinstance(found, list) else []


def skipped_parts(project: Project) -> set[str]:
    return {part.key for part in PARTS if part.key in skipped_in(config_of(part, project), path_to_skipped(part, project))}


def with_skipped(config: dict, path: tuple[str, ...], skipped_keys: list[str]) -> dict:
    """The configuration with `skipped_keys` at `path`. An empty list goes, with the keys that led to nothing else."""
    first_key, *other_keys = path
    inner = config.get(first_key)
    changed = with_skipped(inner if isinstance(inner, dict) else {}, tuple(other_keys), skipped_keys) if other_keys else skipped_keys
    untouched = {key: setting for key, setting in config.items() if key != first_key}
    return {**untouched, first_key: changed} if changed else untouched


def set_skipped(project: Project, key: str, is_skipped: bool) -> None:
    """Stop proposing the part, or propose it again."""
    part = PART_BY_KEY.get(key)
    if part is None:
        raise Invalid(f"no part {key!r}: the parts are {', '.join(PART_BY_KEY)}")
    config, path = config_of(part, project), path_to_skipped(part, project)
    other_keys = [skipped_key for skipped_key in skipped_in(config, path) if skipped_key != key]
    changed_config = with_skipped(config, path, [*other_keys, key] if is_skipped else other_keys)
    if part.owner == PROJECT:
        settings.write_config(project.root, changed_config)
        project.config = changed_config
    else:
        kb.save_config(changed_config)


# ---------------------------------------------------------------------------------------------------------------------
# The command.

MARK_BY_STATUS = {READY: "✓", WRITTEN: "◐", MISSING: "○", SKIPPED: "–", NOT_NEEDED: "·"}
TITLE_BY_OWNER = {PROJECT: "The project's, for everyone who works on it", USER: "Yours, on this computer"}


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def described(state: State) -> str:
    """The state in words, for a line of the list."""
    if state.status == SKIPPED:
        return "Skipped"
    if state.n_of_open_questions:
        return f"{state.detail}, {waiting_items(state)} to answer{', skipped' if state.is_skipped else ''}"
    return f"{state.detail}, {waiting_items(state)} to review" if state.status == WRITTEN else state.detail


def way_to(action: Action) -> str:
    """The command or the request that carries the action out, for someone at a terminal."""
    if action.actor == AGENT:
        return f'Ask the agent: "{action.words}"'
    if action.screen:
        return f"Do it in the web app: kulmine open {action.screen.strip('/')}"
    return f'Ask the agent: "Help me {action.words[0].lower()}{action.words[1:]}"'


def listing(project: Project, is_every_part: bool) -> str:
    state_by_key = states(project)
    width = max(len(part.name) for part in PARTS)
    lines = [project.main.name]
    for owner, title in TITLE_BY_OWNER.items():
        shown_parts = [part for part in PARTS if part.owner == owner
                       and (is_every_part or state_by_key[part.key].status != NOT_NEEDED)]
        lines += ["", title] if shown_parts else []
        lines += [f"  {MARK_BY_STATUS[state_by_key[part.key].status]} {part.name:<{width}}  {described(state_by_key[part.key])}"
                  for part in shown_parts]
    proposed_part = next_part(state_by_key)
    if proposed_part:
        action = action_of(proposed_part, state_by_key[proposed_part.key])
        lines += ["", f"Next: {action.words}. {proposed_part.benefit}",
                  f"{way_to(action)}. To leave it out: kulmine setup skip {proposed_part.key}"]
    file_to_review = next((state.detail for state in state_by_key.values()
                           if state.status == WRITTEN and not state.n_of_open_questions), None)
    if file_to_review:
        lines += ["", f"To review a file: kulmine review {file_to_review}"]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine setup", description=(__doc__ or "").split("\n\n")[0],
                                     epilog=f"The parts: {', '.join(PART_BY_KEY)}.")
    parser.add_argument("action", nargs="?", choices=("list", "skip", "restore"), default="list",
                        help="print the parts (default), stop proposing one, or propose it again")
    parser.add_argument("part", nargs="?", metavar="PART")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                        help="a folder of the project (default: the current one)")
    form = parser.add_mutually_exclusive_group()
    form.add_argument("--json", action="store_true", help="print every part with its state, for a program")
    form.add_argument("--all", action="store_true", help="print also the parts this project has no use for")
    options = parser.parse_args(argv)
    if (options.action == "list") != (options.part is None):
        parser.error("skip and restore take one PART, and the list takes none")
    try:
        project = Project(options.root)
        if options.part:
            set_skipped(project, options.part, options.action == "skip")
        print(json.dumps(snapshot(project), indent=2, ensure_ascii=False) if options.json else listing(project, options.all))
    except (ValueError, OSError, kb.Invalid) as error:
        print(f"kulmine setup: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
