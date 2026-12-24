"""The parts of kulmine a project turns on, off or tunes, and what the project chose for each.

`SETTINGS` lists the parts, each with the hook scripts that only serve it: `run_hook.py` skips those scripts while the
part is off. A hook that serves a part among others asks `chosen(key, folder)` or `is_on(key, folder)`. The web app's
Settings screen shows the list and writes a choice with `choose`.

The choices live under `settings` in the project's `.kulmine/config.json`, as `{"settings": {"verification": "off"}}`. A
part the file leaves out takes its default, and so does every part when the file can't be read. An environment switch
(`Setting.switch`) set to `off` turns the part off in every project.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import NamedTuple

ON, OFF = "on", "off"
CONFIG = Path(".kulmine") / "config.json"
VERIFICATION, INTERACTION, SELF_IMPROVEMENT, GIT = LAYERS = (
    "Verification", "Human-agent interaction", "Self-improvement", "Issue tracking and Git")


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
    # The hook scripts that only serve this part, relative to `hooks/`.
    hooks: tuple[str, ...] = ()


SETTINGS = (
    Setting("verification", VERIFICATION, "Verifier",
            "A separate agent uses every code change as you would before the turn ends. When needed, it skips the changes "
            "too small to check and the work you asked to be rough.",
            default="auto", options={"auto": "When needed", "always": "Always", OFF: "Off"}, switch="KULMINE_VERIFY",
            hooks=("verify/require_verification.py",)),
    Setting("reply_checks", VERIFICATION, "Reply checks",
            "A final reply that is too long, unclear or misquotes you goes back to the agent once.",
            switch="KULMINE_STYLE", hooks=("chat/check_final_message.py", "chat/limit_questions.py")),
    Setting("writing_checks", VERIFICATION, "Writing checks",
            "Files, commits, issues and comments follow the writing rules, and code follows the naming rules.",
            switch="KULMINE_STYLE",
            hooks=("writing/check_written_text.py", "writing/deny_unchecked_shell_writes.py", "judge/judge_text.py",
                   "instructions/harness_files.py")),
    Setting("source_checks", VERIFICATION, "Source checks",
            "The agent stops when a link or a file you gave it doesn't open.",
            switch="KULMINE_STYLE", hooks=("sources/require_user_sources.py",)),
    Setting("solutions", INTERACTION, "Solutions",
            "Long-term builds what will hold as the project grows. MVP builds the least that solves the problem and names "
            "what it left out.",
            default="long-term", options={"long-term": "Long-term", "mvp": "MVP"}),
    Setting("context_marks", INTERACTION, "Unreviewed context",
            "The agent hears which docs, decisions, glossary terms and issues nobody approved, and checks them before it "
            "builds on them.",
            switch="KULMINE_CONTEXT", hooks=("context/mark_unapproved_context.py",)),
    Setting("kb_notes", SELF_IMPROVEMENT, "Your notes",
            "Each message brings the agent the notes of your KB on its subject.",
            switch="KULMINE_STYLE",
            hooks=("vault/find_vault_notes.py", "vault/inject_profile.py", "vault/suggest_vault_connect.py",
                   "vault/require_page_terms.py")),
    Setting("commits", GIT, "Commits",
            "The agent commits every change it makes before the turn ends, on a new branch when you are on the default one. "
            "Tell it not to commit, and it leaves the files as they are.",
            switch="KULMINE_STYLE", hooks=("git/require_commit.py",)),
    Setting("commit_notes", GIT, "Session of each commit",
            "Each commit made on this computer carries the id of its session and agent, in a git note. Run "
            "kulmine blame FILE:LINE to go from a line of code to the request behind it.",
            switch="KULMINE_STYLE", hooks=("git/note_commits.py",)),
)
SETTING_BY_KEY = {setting.key: setting for setting in SETTINGS}


class Invalid(ValueError):
    """A choice no setting offers, or a configuration file that can't take it."""


def project(start: Path) -> Path:
    """The nearest folder, from `start` upwards, with `.kulmine/config.json`; `start` itself when there is none. A git
    worktree kept inside the project's folder finds the project's file this way."""
    for folder in (start, *start.parents):
        if (folder / CONFIG).is_file():
            return folder
    return start


def read_config(folder: Path) -> dict:
    """The project's configuration file as written; empty when there is none."""
    file = project(folder) / CONFIG
    try:
        config = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise Invalid(f"{file} can't be read: {error}") from error
    if not isinstance(config, dict):
        raise Invalid(f"{file} must contain a JSON object")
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
    except (Invalid, OSError):
        return setting.default


def is_on(key: str, folder: Path | str | None = None) -> bool:
    return chosen(key, folder) != OFF


def is_hook_off(script: str) -> bool:
    """Whether the hook `script`, a path relative to `hooks/`, only serves a part that is off in the current project."""
    return any(script in setting.hooks and not is_on(setting.key) for setting in SETTINGS)


def choose(folder: Path, key: str, option: str) -> None:
    """Write the project's choice for the part `key` and keep the rest of its configuration file. A choice equal to the
    default leaves the file, so the project follows a later change of the default."""
    setting = SETTING_BY_KEY.get(key)
    if setting is None or option not in setting.options:
        raise Invalid(f"no setting {key!r} with the option {option!r}")
    config = read_config(folder)
    choice_by_key = config.pop("settings", None)
    choice_by_key = {**(choice_by_key if isinstance(choice_by_key, dict) else {}), key: option}
    if option == setting.default:
        del choice_by_key[key]
    if choice_by_key:
        config["settings"] = choice_by_key
    file = project(folder) / CONFIG
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def snapshot(folder: Path) -> dict:
    """The parts by layer with the project's choice for each, and the file that holds the choices."""
    config = read_config(folder)
    return {"file": str(project(folder) / CONFIG), "layers": [
        {"name": layer, "settings": [
            {"key": setting.key, "label": setting.label, "description": setting.description,
             "options": [{"option": option, "label": label} for option, label in setting.options.items()],
             "choice": choice(setting, config), "switch": setting.switch if is_switched_off(setting) else None}
            for setting in SETTINGS if setting.layer == layer]}
        for layer in LAYERS if any(setting.layer == layer for setting in SETTINGS)]}
