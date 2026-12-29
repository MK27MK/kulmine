#!/usr/bin/env python3
"""The parts of kulmine a user sets up, and the state of each in the open project.

    kulmine setup [--json | --all] [--root DIR]    print the parts, the state of each and the next step
    kulmine setup skip NAME [--root DIR]           stop proposing a part, or the parts of a step
    kulmine setup restore NAME [--root DIR]        propose it again

`PARTS` is the one list: the terminal prints it, and every other place that guides the user (the Settings screen, the row above
the prompt, the `config` skill) reads it with `snapshot` or `next_step`. The state of a part comes from the files and the
credentials themselves, so it is right also after a change made by hand or in another program. The list never asks a service: a
credential that Linear revoked still counts as there.

A step is a group of parts to set up together. kulmine proposes the ones in `STEPS` at the start, one at a time. The user meets
the other parts in the list, or in a suggestion once no step is left and the project shows a reason for one.

A file the agent wrote is ready once the user has answered the questions in it and approved its text. The next step waits for
the answers and never for the approval.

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
from collections.abc import Callable, Iterable
from functools import cached_property
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

PLUGIN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("app", "hooks", "hooks/git", "hooks/verify", "skills/self-improvement/instructing-agents/scripts",
                                                    "skills/config/scripts", "skills/pages/scripts")]
import kb  # noqa: E402
import repository  # noqa: E402
import settings  # noqa: E402

# The owners of a part.
PROJECT, USER = "project", "user"
# A written part is a file that waits for the user's answers or approval.
READY, WRITTEN, MISSING, SKIPPED, NOT_NEEDED = "ready", "written", "missing", "skipped", "not needed"
GLOSSARY = "GLOSSARY.md"
VERIFY_SKILL = ".claude/skills/verify/SKILL.md"
# A copied library and the docs have files of their own.
OUTSIDE_THE_CODE = (":!.kulmine/", ":!vendor/", ":!docs/")
# The files a user interface is made of, as git pathspecs.
INTERFACE_FILES = (*(f"*.{suffix}" for suffix in ("html", "css", "scss", "less", "tsx", "jsx", "vue", "svelte", "astro",
                                                  "storyboard", "xib", "xaml", "qml")), "*.xcassets/*", *OUTSIDE_THE_CODE)
# The files of a sign-in or a payment, as git pathspecs.
SENSITIVE_FILES = (*(f":(icase)*{word}*" for word in ("login", "signin", "sign_in", "sign-in", "signup", "oauth", "authenticat",
                                                     "password", "credential", "payment", "billing")),
                   ":!*.md", *OUTSIDE_THE_CODE)
# The data of the Claude desktop app, on Windows and on a Mac.
CLAUDE_APP_FOLDER = Path(os.environ.get("APPDATA") or Path.home() / "Library" / "Application Support") / "Claude"
# The prompt of a scheduled maintenance.
MAINTENANCE_INVOCATION = "/kulmine:self-improvement maintenance"
# The file that the longer prompt of an older task names.
MAINTENANCE_FILE = "skills/maintenance/SKILL.md"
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
    # The words of the button, for a part that needs another action than the one of its status.
    action_words: str = ""
    status_when_skipped: str = SKIPPED
    is_skipped: bool = False

    @property
    def is_left(self) -> bool:
        """Whether the part still needs the user or the agent. A text that only waits for its approval already works."""
        return not self.is_skipped and (self.status == MISSING or self.n_of_open_questions > 0)


class Action(NamedTuple):
    """The user carries out an action with a choice or a sign-in on a screen of the web app, and the agent any other one when the
    user sends it the request."""

    # The words of the button, empty for a part that needs nothing.
    words: str = ""
    screen: str = ""
    request: str = ""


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

    def first_file(self, pathspecs: Iterable[str]) -> str:
        """The first file of the project that git finds with the pathspecs, or an empty string."""
        return (repository.git(self.root, "ls-files", "-co", "--exclude-standard", "--", *pathspecs) or "").partition("\n")[0]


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
    if project.holder_of("DESIGN.md") is None and not project.first_file(INTERFACE_FILES):
        return State(NOT_NEEDED, "The project has no interface")
    return file_state(project, "DESIGN.md")


def security_state(project: Project) -> State:
    return file_state(project, "SECURITY.md")


def glossary_state(project: Project) -> State:
    return file_state(project, GLOSSARY)


def verify_state(project: Project) -> State:
    if not settings.is_on("verification", project.root):
        return State(NOT_NEEDED, "The verifier is off in this project")
    # A repository with several apps has the skill of each in the app's folder.
    file = VERIFY_SKILL if project.holder_of(VERIFY_SKILL) else project.first_file((f"*/{VERIFY_SKILL}",)) or VERIFY_SKILL
    return file_state(project, file, "The verifier looks for the app's start command at each check")


def linear_state(project: Project) -> State:
    import linear  # noqa: PLC0415

    if not project.tracker:
        return State(MISSING, "No workspace yet")
    team, workspace = project.tracker.get("team"), project.tracker.get("workspace")
    if not workspace:
        return State(MISSING, f"Team {team} has no workspace yet")
    server = linear.server_name(workspace)
    if not any(server in (linear.read_json(root / ".mcp.json").get("mcpServers") or {}) for root in (project.root, project.main)):
        return State(MISSING, f"The project's .mcp.json lacks the server {server}")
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
    if any((root / "vendor" / "kulmine").is_dir() for root in (project.root, project.main)):
        return State(READY, "The project has its copy of kulmine in vendor/kulmine")
    return State(MISSING, "The sessions on claude.ai/code run without kulmine")


def desktop_state(project: Project) -> State:
    import desktop  # noqa: PLC0415

    if sys.platform != "darwin":
        return State(NOT_NEEDED, "The app is for macOS")
    app = desktop.installed_app()
    return State(READY, str(app)) if app else State(MISSING, "kulmine opens in a tab of your browser")


def kb_state(project: Project) -> State:
    folder = kb.connected()
    if folder is None:
        return State(MISSING, "No folder of notes connected")
    return State(READY, f"{folder}, {counted(len(kb.notes(folder)), 'note')} the agent can read")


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
        return State(MISSING, f"The last backup failed: {backup['error']}", action_words="See the failed backup")
    interval = f"Every {counted(backup['minutes'], 'minute')}"
    if not backup["has_remote"]:
        # A user who declines the copy on GitHub keeps a backup that works.
        return State(MISSING, f"{interval}, on this computer alone", action_words="Copy the notes to GitHub", status_when_skipped=READY)
    return State(READY, f"{interval}, to GitHub")


def private_words_state(project: Project) -> State:
    import personal_data  # noqa: PLC0415

    if not settings.is_on("push_check", project.root):
        return State(NOT_NEEDED, "The check for personal data in pushes is off in this project")
    n_of_words = len(personal_data.private_words())
    if not n_of_words:
        return State(MISSING, "The check for personal data in pushes knows none of your private names yet")
    return State(READY, f"{counted(n_of_words, 'name')} on your list")


def scheduled_prompts(folder: Path) -> Iterable[str]:
    """The texts of the active scheduled tasks that run in the folder. The Claude app lists its tasks in a file of its own,
    whose format no document describes: an unreadable list counts as empty. A task's prompt stays on the disk after the
    user deletes the task, so the list decides."""
    for task_list in CLAUDE_APP_FOLDER.glob("claude-code-sessions/*/*/scheduled-tasks.json"):
        try:
            for task in json.loads(task_list.read_text(encoding="utf-8"))["scheduledTasks"]:
                if task["enabled"] and Path(task["cwd"]).resolve() == folder.resolve():
                    yield Path(task["filePath"]).read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError, KeyError, TypeError):
            continue


def maintenance_state(project: Project) -> State:
    if not any(MAINTENANCE_INVOCATION in prompt or MAINTENANCE_FILE in prompt for prompt in scheduled_prompts(project.main)):
        return State(MISSING, "It runs only when you type /kulmine:maintenance")
    checked_commit = repository.common_folder(project.root) / "refs" / "kulmine" / "maintenance"
    if not checked_commit.is_file():
        return State(READY, "Scheduled, no run yet")
    return State(READY, f"Last run on {datetime.date.fromtimestamp(checked_commit.stat().st_mtime).isoformat()}")


# ---------------------------------------------------------------------------------------------------------------------
# The reasons to suggest a part, each an empty string in a project without one.

def reason_for_security(project: Project) -> str:
    file = project.first_file(SENSITIVE_FILES)
    return f"{file} deals with sign-ins, passwords or payments." if file else ""


def reason_for_backup(project: Project) -> str:
    return "Your latest notes are on this computer alone, so a broken disk takes them away."


# ---------------------------------------------------------------------------------------------------------------------
# The list.

class Part(NamedTuple):
    key: str
    owner: str
    name: str
    # The gain for the user, in one sentence that starts with a verb.
    benefit: str
    # The words of the button that sets the part up, and of the one that changes it later.
    action: str
    change: str
    find_state: Callable[[Project], State]
    # The screen of the web app for both. Without one the agent does it.
    screen: str = ""
    find_reason: Callable[[Project], str] | None = None
    # Whether a part of the user's differs from project to project.
    is_per_project: bool = False


PARTS = (
    Part("product", PROJECT, "Product direction",
         "Starts every session from your vision, your priorities and the amount to build ahead of growth.",
         "Write PRODUCT.md", "Update", product_state),
    Part("design", PROJECT, "Design rules",
         "Keeps each new screen in your visual identity and your interface rules.",
         "Write DESIGN.md", "Update", design_state),
    Part("verify", PROJECT, "Verify skill",
         "Gives the verifier, the agent that tries each code change before you see it, the steps to start and use your app.",
         "Create the verify skill", "Update", verify_state),
    Part("linear", PROJECT, "Linear",
         "Gives each piece of work an issue with its state, its page and its result.",
         "Connect Linear", "Change", linear_state, screen="/settings#linear"),
    Part("languages", PROJECT, "Languages",
         "Sets the language of the issues, of the committed text and of the chat.",
         "Choose the languages", "Change", languages_state, screen="/settings#languages"),
    Part("security", PROJECT, "Threat model",
         "Tells the agent which attacks to protect against and which risks you accept.",
         "Write SECURITY.md", "Update", security_state, find_reason=reason_for_security),
    Part("glossary", PROJECT, "Glossary",
         "Gives each thing in the project one name, in the code and in the chat.",
         "Write GLOSSARY.md", "Update", glossary_state),
    Part("cloud", PROJECT, "Cloud sessions",
         "Brings kulmine to the sessions you open on claude.ai/code.",
         "Set up cloud sessions", "Check", cloud_state),
    Part("kb", USER, "Knowledge base (KB)",
         "Hands the agent your own notes on the subject of each message.",
         "Choose your notes folder", "Change", kb_state, screen="/kb#settings"),
    Part("private_folders", USER, "Private folders",
         "Keeps the folders you choose, such as a diary, out of every session.",
         "Choose private folders", "Change", private_folders_state, screen="/kb#settings"),
    Part("kb_backup", USER, "KB backup",
         "Commits your notes at regular intervals and sends them to GitHub.",
         "Turn on the backup", "Change", kb_backup_state, screen="/kb#settings", find_reason=reason_for_backup),
    Part("linear_sign_in", USER, "Linear sign-in",
         "Lets the agent read and write the issues of this project.",
         "Sign in to Linear", "Change", linear_sign_in_state, screen="/settings#linear_sign_in", is_per_project=True),
    Part("private_words", USER, "Private names",
         "Stops a push to a public repository that would publish the name of a customer or of a private project.",
         "Choose the private names", "Change", private_words_state, screen="/settings#private_words"),
    Part("desktop", USER, "Desktop app",
         "Gives kulmine its own window and its place in the Dock.",
         "Install the app", "", desktop_state, screen="/settings#desktop"),
    Part("maintenance", USER, "Scheduled maintenance",
         "Keeps docs, instructions and issues true to the code, every two days.",
         "Schedule maintenance", "Change", maintenance_state, is_per_project=True),
)
PART_BY_KEY = {part.key: part for part in PARTS}
SUGGESTED_PARTS = tuple(part for part in PARTS if part.find_reason)


class Step(NamedTuple):
    key: str
    part_keys: tuple[str, ...]
    name: str
    # The words of the button while several parts are missing.
    action: str = ""


# The parts the agent prepares alone come first, so the user has a gain before the first choice.
STEPS = (Step("project", ("product", "design", "verify"), "Project files", "Prepare the project"),
         *(Step(key, (key,), PART_BY_KEY[key].name) for key in ("kb", "linear", "linear_sign_in")))
STEP_PARTS = tuple(PART_BY_KEY[key] for step in STEPS for key in step.part_keys)


def state_of(part: Part, project: Project, skipped_keys: set[str]) -> State:
    if part.owner == USER and settings.is_cloud_session():
        return State(NOT_NEEDED, "It is on your computer, out of a cloud session's reach")
    state = part.find_state(project)._replace(is_skipped=part.key in skipped_keys)
    return state._replace(status=state.status_when_skipped) if state.is_skipped and state.status == MISSING else state


def states(project: Project, parts: Iterable[Part] = PARTS) -> dict[str, State]:
    """The state of each part, by its key."""
    skipped_keys = skipped_parts(project)
    return {part.key: state_of(part, project, skipped_keys) for part in parts}


def waiting_items(state: State) -> str:
    """The items a written part waits for, counted: the user answers the questions first, because an answer changes the text."""
    if state.n_of_open_questions:
        return counted(state.n_of_open_questions, "question")
    return counted(state.n_of_unapproved, "term" if state.detail == GLOSSARY else "section")


def request_for(key: str) -> str:
    """The message that has the agent set up a part or a step."""
    return f"/kulmine:config {key}"


def action_of(part: Part, state: State) -> Action:
    """The action the part needs now: the one that sets it up or changes it, or the user's on the text the agent wrote."""
    if state.n_of_open_questions:
        return Action(f"Answer {waiting_items(state)}", request=request_for(part.key))
    if state.status == WRITTEN:
        return Action(f"Review {waiting_items(state)}", f"/context#{quote(state.detail)}")
    words = state.action_words or (part.change if state.status == READY else part.action)
    if not words:
        return Action()
    return Action(words, part.screen) if part.screen else Action(words, request=request_for(part.key))


def listed(names: list[str]) -> str:
    """The names in a sentence: `a, b and c`."""
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))


def proposal(step: Step, state_by_key: dict[str, State]) -> tuple[Action, str]:
    """The action of a step and its gain, by the parts of it still to set up."""
    parts_left = [PART_BY_KEY[key] for key in step.part_keys if state_by_key[key].is_left]
    if len(parts_left) == 1:
        return action_of(parts_left[0], state_by_key[parts_left[0].key]), parts_left[0].benefit
    request = request_for(step.key)
    missing_parts = [part for part in parts_left if state_by_key[part.key].status == MISSING]
    if missing_parts:
        written_texts = listed([f"the {part.name.lower()}" for part in missing_parts])
        return Action(step.action, request=request), (f"The agent reads the code, writes {written_texts}, and asks you about the "
                                                      "points the code leaves open.")
    n_of_questions = sum(state_by_key[part.key].n_of_open_questions for part in parts_left)
    files = listed([state_by_key[part.key].detail for part in parts_left])
    return Action(f"Answer {counted(n_of_questions, 'question')}", request=request), f"Your answers complete {files}."


def next_step(state_by_key: dict[str, State]) -> dict | None:
    """The step to propose now, or None when all are set up or skipped. It needs the states of `STEP_PARTS` alone."""
    steps_left = [step for step in STEPS if any(state_by_key[key].is_left for key in step.part_keys)]
    if not steps_left:
        return None
    step = steps_left[0]
    action, benefit = proposal(step, state_by_key)
    return {"key": step.key, "owner": PART_BY_KEY[step.part_keys[0]].owner, "name": step.name, "benefit": benefit,
            "action": action._asdict(), "n_of_steps_left": len(steps_left)}


def suggestion(project: Project, state_by_key: dict[str, State]) -> dict | None:
    """The first missing part the project shows a reason for, to propose once no step is left. The user who declines it skips
    the part. It needs the states of `SUGGESTED_PARTS` alone."""
    for part in SUGGESTED_PARTS:
        reason = part.find_reason(project) if state_by_key[part.key].is_left else ""
        if reason:
            return {"key": part.key, "owner": part.owner, "name": part.name, "reason": reason, "benefit": part.benefit,
                    "action": action_of(part, state_by_key[part.key])._asdict()}
    return None


def snapshot(project: Project) -> dict:
    """The parts with their states, for the places that guide the user."""
    state_by_key = states(project)
    step = next_step(state_by_key)
    return {"project": project.main.name, "next": step, "suggestion": None if step else suggestion(project, state_by_key),
            "part_keys_by_step": {step.key: step.part_keys for step in STEPS},
            "parts": [{"key": part.key, "owner": part.owner, "name": part.name, "benefit": part.benefit,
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


def texts_at(config: dict, path: tuple[str, ...]) -> list[str]:
    """The texts of the list at `path`, a key for each level of the configuration."""
    found = config
    for key in path:
        found = found.get(key) if isinstance(found, dict) else None
    return [text for text in found if isinstance(text, str)] if isinstance(found, list) else []


def with_texts_at(config: dict, path: tuple[str, ...], texts: list[str]) -> dict:
    """The configuration with `texts` at `path`. An empty list goes, with the keys that led to nothing else."""
    first_key, *other_keys = path
    inner = config.get(first_key)
    changed = with_texts_at(inner if isinstance(inner, dict) else {}, tuple(other_keys), texts) if other_keys else texts
    untouched = {key: setting for key, setting in config.items() if key != first_key}
    return {**untouched, first_key: changed} if changed else untouched


def skipped_parts(project: Project) -> set[str]:
    return {part.key for part in PARTS if part.key in texts_at(config_of(part, project), path_to_skipped(part, project))}


def parts_named(project: Project, name: str, is_skipped: bool) -> list[Part]:
    """The part called `name`, or the parts of the step called so: to skip, only the ones still to set up."""
    step = next((step for step in STEPS if step.key == name and len(step.part_keys) > 1), None)
    if step:
        parts = [PART_BY_KEY[key] for key in step.part_keys]
        state_by_key = states(project, parts)
        return [part for part in parts if state_by_key[part.key].is_left or not is_skipped]
    if name not in PART_BY_KEY:
        raise Invalid(f"no part {name!r}: the parts are {', '.join(PART_BY_KEY)}")
    return [PART_BY_KEY[name]]


def set_skipped(project: Project, names: Iterable[str], is_skipped: bool) -> list[Part]:
    """Stop proposing the parts, or propose them again. Returns the parts it changed."""
    already_skipped = skipped_parts(project)
    changed_parts = [part for name in names for part in parts_named(project, name, is_skipped)
                     if (part.key in already_skipped) != is_skipped]
    for part in changed_parts:
        config, path = config_of(part, project), path_to_skipped(part, project)
        other_keys = [key for key in texts_at(config, path) if key != part.key]
        changed_config = with_texts_at(config, path, [*other_keys, part.key] if is_skipped else other_keys)
        if part.owner == PROJECT:
            settings.write_config(project.root, changed_config)
            project.config = changed_config
        else:
            kb.save_config(changed_config)
    return changed_parts


# ---------------------------------------------------------------------------------------------------------------------
# The command.

MARK_BY_STATUS = {READY: "✓", WRITTEN: "◐", MISSING: "○", SKIPPED: "–", NOT_NEEDED: "·"}
TITLE_BY_OWNER = {PROJECT: "Project (for everyone who works on it)", USER: "Personal (on this computer)"}


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def described(state: State) -> str:
    """The state in words, for a line of the list."""
    if state.status == SKIPPED:
        return "Skipped"
    waiting_words = (f", {waiting_items(state)} to {'answer' if state.n_of_open_questions else 'review'}"
                     if state.status == WRITTEN else "")
    return f"{state.detail}{waiting_words}{', proposed no more' if state.is_skipped else ''}"


def way_to(action: Action) -> str:
    """The command or the request that carries the action out, for someone at a terminal."""
    if action.request:
        return f"Type in Claude Code: {action.request}"
    screen = action.screen.strip("/")
    return f"Open its screen: kulmine open {repr(screen) if '#' in screen else screen}"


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
    step = next_step(state_by_key)
    proposed = step or suggestion(project, state_by_key)
    if proposed:
        action = Action(**proposed["action"])
        opening = (f"Next: {action.words} ({counted(step['n_of_steps_left'], 'step')} left)." if step
                   else f"Suggested: {action.words}. {proposed['reason']}")
        lines += ["", f"{opening} {proposed['benefit']}", way_to(action), f"To leave it out: kulmine setup skip {proposed['key']}"]
    files_to_review = [state.detail for state in state_by_key.values()
                       if state.status == WRITTEN and not state.n_of_open_questions]
    if files_to_review:
        lines += ["", "To review:", *(f"  kulmine review {file}" for file in files_to_review)]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine setup", description=(__doc__ or "").split("\n\n")[0],
                                     epilog=f"The parts: {', '.join(PART_BY_KEY)}. The step `project` holds "
                                            f"{listed(list(STEPS[0].part_keys))}.")
    parser.add_argument("action", nargs="?", choices=("list", "skip", "restore"), default="list",
                        help="print the parts (default), stop proposing one, or propose it again")
    parser.add_argument("name", nargs="?", metavar="NAME", help="a part, or a step")
    parser.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                        help="a folder of the project (default: the current one)")
    form = parser.add_mutually_exclusive_group()
    form.add_argument("--json", action="store_true", help="print every part with its state, for a program")
    form.add_argument("--all", action="store_true", help="print also the parts this project has no use for")
    options = parser.parse_args(argv)
    if (options.action == "list") != (options.name is None):
        parser.error("skip and restore take one NAME, and the list takes none")
    try:
        project = Project(options.root)
        if options.name:
            is_skipped = options.action == "skip"
            names = [part.name for part in set_skipped(project, [options.name], is_skipped)]
            if not options.json:
                change = "kulmine proposes it no more" if is_skipped else "kulmine proposes it again"
                print(f"{listed(names)}: {change}.\n" if names else "Nothing to change.\n")
        print(json.dumps(snapshot(project), indent=2, ensure_ascii=False) if options.json else listing(project, options.all))
    except (ValueError, OSError, kb.Invalid) as error:
        print(f"kulmine setup: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
