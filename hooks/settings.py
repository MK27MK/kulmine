"""The parts of kulmine a project turns on, off or tunes, and what the project chose for each.

`SETTINGS` lists the parts, each with the hooks and the guides that only serve it: while the part is off, `run_hook.py`
skips those scripts and `guides/inject_guides.py` leaves those guides out. A hook that serves a part among others asks
`chosen(key, folder)` or `is_on(key, folder)`. The web app's Settings screen shows the list and writes a choice with
`choose`; its Architecture screen shows the same names, and the files that are off.

The choices live under `settings` in the project's `.kulmine/config.json`, as `{"settings": {"verification": "off"}}`: the
one in the repository's main checkout (`folder_of_choices`), so that a choice reaches the worktrees too. A part the file
leaves out takes its default, and so does every part when the file can't be read. An environment switch (`Setting.switch`)
set to `off` turns the part off in every project, with the files `FILES_BY_SWITCH` adds to it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import NamedTuple

from repository import git, main_checkout

ON, OFF = "on", "off"
CONFIG = Path(".kulmine") / "config.json"
# The layers of kulmine, in the order the Settings and Architecture screens show them.
SELF_IMPROVEMENT, INTERACTION, VERIFICATION, GIT = LAYERS = (
    "Self-improvement", "Human-agent interaction", "Verification", "Issue tracking and Git")


class Setting(NamedTuple):
    key: str
    layer: str
    label: str
    description: str
    default: str = ON
    # The options in the order the screen shows them, each with its label.
    options: dict[str, str] = {ON: "On", OFF: "Off"}
    # The environment variable that turns the part off in every project while it is `off`.
    switch: str | None = None
    # The hook scripts and the interface modules that only serve this part, relative to `hooks/`, and its guides, relative
    # to `rules/`.
    hooks: tuple[str, ...] = ()
    guides: tuple[str, ...] = ()

    @property
    def files(self) -> tuple[str, ...]:
        """The hooks and the guides that only serve this part, as paths in the plugin."""
        return (*(f"hooks/{script}" for script in self.hooks), *(f"rules/{guide}" for guide in self.guides))


SETTINGS = (
    Setting("verification", VERIFICATION, "Verifier",
            "Checks each code change before the turn ends: a separate agent uses the app as you would. \"When needed\" "
            "skips tiny changes and work you asked to leave rough or unchecked.",
            default="auto", options={"auto": "When needed", "always": "Always", OFF: "Off"}, switch="KULMINE_VERIFY",
            hooks=("verify/require_verification.py",)),
    Setting("reply_checks", VERIFICATION, "Reply checks",
            "Returns a final reply to the agent once if it is too long, unclear or misquotes you.",
            switch="KULMINE_STYLE", hooks=("chat/check_final_message.py", "chat/limit_questions.py")),
    Setting("writing_checks", VERIFICATION, "Writing checks",
            "Sends back files, commits, issues and comments that break the writing rules, and code that breaks the naming "
            "rules.",
            switch="KULMINE_STYLE",
            hooks=("writing/check_written_text.py", "writing/deny_unchecked_shell_writes.py", "judge/judge_text.py",
                   "instructions/show_harness_rules.py"),
            guides=("harness-files.md", "naming.md", "writing.md")),
    Setting("source_checks", VERIFICATION, "Source checks",
            "Stops the agent when a link or a file you gave doesn't open.",
            switch="KULMINE_STYLE", hooks=("sources/require_user_sources.py",)),
    Setting("manual_steps", INTERACTION, "Manual steps",
            "Decides who merges, pushes and deploys the finished work. \"Never\": the agent takes every step it can. "
            "\"Adaptive\": the agent merges small, tested changes on your computer and leaves you the other merges, the "
            "pushes and the deploys. \"Always\": you take each of them.",
            default="adaptive", options={"never": "Never", "adaptive": "Adaptive", "always": "Always"},
            switch="KULMINE_STYLE", guides=("manual-steps.md",)),
    Setting("context_marks", INTERACTION, "Unreviewed context",
            "Warns the agent about unreviewed docs, decisions and glossary terms, so it checks them first. The issues the "
            "agent wrote as its own Linear user count too.",
            switch="KULMINE_CONTEXT", hooks=("context/mark_unapproved_context.py",)),
    Setting("kb_notes", SELF_IMPROVEMENT, "KB notes",
            "Gives the agent the notes about each message and the KB skills for your tasks, from My KB and AI KB.",
            switch="KULMINE_STYLE",
            hooks=("kb/search_kb.py", "kb/show_kb_skills.py", "kb/open_cloud_kb.py", "kb/require_page_terms.py",
                   "kb/check_agent_notes.py"),
            guides=("kb.md",)),
    Setting("result_comments", GIT, "Result comments",
            "Blocks an issue's move to review or done until the agent has left a comment with the result.",
            switch="KULMINE_STYLE", hooks=("issues/require_result_comment.py",)),
    Setting("commits", GIT, "Commits",
            "Asks the agent to commit its changes before the turn ends, on a new branch when you are on the default one. "
            "To stop the commits for a session, tell the agent not to commit.",
            switch="KULMINE_STYLE", hooks=("git/require_commit.py",), guides=("git.md",)),
    Setting("commit_notes", GIT, "Note on each commit",
            "Adds a git note with the session and the agent to each commit an agent makes on this computer. Ask Claude why a line "
            "of code exists, and it traces the line to your request.",
            switch="KULMINE_STYLE", hooks=("git/note_commits.py",)),
    Setting("push_check", GIT, "Personal data in pushes",
            "A push to a public repository stops when it would publish a private email address, a secret, a path of your home "
            "folder or a word of your own list. It holds in your terminal too. Fill the list in \"Private names\", under "
            "\"Personal\" in Settings.",
            switch="KULMINE_STYLE", hooks=("git/install_push_check.py", "git/check_push.py")),
)
SETTING_BY_KEY = {setting.key: setting for setting in SETTINGS}
# What an environment switch turns off beside the parts that name it: the guides no project turns off by itself.
FILES_BY_SWITCH = {"KULMINE_STYLE": ("hooks/guides/inject_guides.py", "hooks/guides/inject_languages.py",
                                     "hooks/guides/inject_tracker.py", "rules/judgment.md", "rules/replies.md",
                                     "rules/solutions.md")}


class Invalid(ValueError):
    """A choice no setting offers, or a configuration file that can't take it."""


def is_cloud_session() -> bool:
    """Whether Claude Code runs in the cloud, on a computer without the user's files and credentials."""
    return os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def project(start: Path) -> Path:
    """The nearest folder, from `start` upwards, with `.kulmine/config.json`; `start` itself when there is none. A git
    worktree kept inside the project's folder finds the project's file this way, and so does a cloud session's clone of a
    repository that keeps the file out of git: the environment's setup script writes it in the folder above."""
    for folder in (start, *start.parents):
        if (folder / CONFIG).is_file():
            return folder
    return start


def folder_of_choices(start: Path) -> Path:
    """The folder whose configuration file holds the choices for the project around `start`: the main checkout of its
    repository, since a worktree may have a copy of the file from another branch, or none. Outside a repository, the
    `project`."""
    return main_checkout(str(start)) or project(start)


def read_config(folder: Path) -> dict:
    """The configuration file with the project's choices, as written; empty when there is none."""
    file = folder_of_choices(folder) / CONFIG
    try:
        config = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise Invalid(f"kulmine can't read {file}. Correct the file: {error}.") from error
    if not isinstance(config, dict):
        raise Invalid(f"{file} must contain a JSON object.")
    return config


def is_switched_off(setting: Setting) -> bool:
    """Whether the environment turns the part off, whatever the project chose."""
    return setting.switch is not None and os.environ.get(setting.switch) == OFF


def choice(setting: Setting, config: dict) -> str:
    """The option the project's configuration names, or the default when it names none the setting has."""
    choice_by_key = config.get("settings")
    option = choice_by_key.get(setting.key) if isinstance(choice_by_key, dict) else None
    return option if isinstance(option, str) and option in setting.options else setting.default


def chosen(key: str, folder: Path | str | None = None) -> str:
    """The option in force for the part `key` in the project around `folder`, by default the current directory."""
    setting = SETTING_BY_KEY[key]
    if is_switched_off(setting):
        return OFF
    try:
        return choice(setting, read_config(Path(folder or os.getcwd())))
    except (ValueError, OSError):
        return setting.default


def is_on(key: str, folder: Path | str | None = None) -> bool:
    return chosen(key, folder) != OFF


def is_file_off(file: str, folder: Path | str | None = None) -> bool:
    """Whether the hook or the guide `file`, a path in the plugin, is off in the project around `folder`, by default the
    current directory: it only serves a part that is off, or the environment turns it off."""
    return any(file in setting.files and not is_on(setting.key, folder) for setting in SETTINGS) or any(
        file in files and os.environ.get(switch) == OFF for switch, files in FILES_BY_SWITCH.items())


def choose(folder: Path, key: str, option: str) -> None:
    """Write the project's choice for the part `key` and keep the rest of its configuration file. A choice equal to the
    default leaves the file, so the project follows a later change of the default."""
    setting = SETTING_BY_KEY.get(key)
    if setting is None or option not in setting.options:
        raise Invalid(f"No setting {key!r} has the option {option!r}. Reload the page.")
    config = read_config(folder)
    choice_by_key = config.pop("settings", None)
    choice_by_key = {**(choice_by_key if isinstance(choice_by_key, dict) else {}), key: option}
    if option == setting.default:
        del choice_by_key[key]
    if choice_by_key:
        config["settings"] = choice_by_key
    write_config(folder, config)


def write_config(folder: Path, config: dict) -> None:
    """Write the configuration file that `read_config` reads, in the layout it has. A choice made and taken back leaves git with
    nothing to commit, so an empty configuration keeps its file only where git tracks it."""
    # Every hook imports this file, and few of them write a choice.
    import json_layout
    main = folder_of_choices(folder)
    file = (main / CONFIG).resolve()
    if not config and not git(main, "ls-files", "--", str(CONFIG)):
        file.unlink(missing_ok=True)
        return
    new_text = json_layout.updated(file.read_text(encoding="utf-8") if file.is_file() else "{}\n", config)
    file.parent.mkdir(parents=True, exist_ok=True)
    # The file changes in one step: a hook may read it at any moment.
    new_file = file.with_name(f"{file.name}.{os.getpid()}.new")
    new_file.write_text(new_text, encoding="utf-8")
    new_file.replace(file)


def project_name(folder: Path) -> str:
    """The name of the project the choices belong to: in a worktree, the one of the main checkout."""
    return folder_of_choices(folder).resolve().name


def snapshot(folder: Path) -> dict:
    """The parts by layer with the project's choice for each, the project's name and the file that holds the choices."""
    config = read_config(folder)
    return {"project": project_name(folder), "file": str(folder_of_choices(folder) / CONFIG), "layers": [
        {"name": layer, "settings": [
            {"key": setting.key, "label": setting.label, "description": setting.description,
             "options": [{"option": option, "label": label} for option, label in setting.options.items()],
             "choice": choice(setting, config), "switch": setting.switch if is_switched_off(setting) else None}
            for setting in SETTINGS if setting.layer == layer]}
        for layer in LAYERS if any(setting.layer == layer for setting in SETTINGS)]}
