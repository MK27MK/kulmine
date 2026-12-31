"""The project's configuration file, `.kulmine/config.json`, and the options that tune a part of kulmine.

`SETTINGS` lists the parts with more to choose than on and off, each with its options. The project's choices are under
`settings` in the file, as `{"settings": {"manual_steps": "never"}}`, beside the ones that turn kulmine on and off
(`switches.py`). The file is the one in the repository's main checkout (`folder_of_choices`), so that a choice reaches the
worktrees too. A choice the file leaves out takes its default, and so does every choice when the file can't be read.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import NamedTuple

from repository import git, main_checkout

CONFIG = Path(".kulmine") / "config.json"


class Option(NamedTuple):
    label: str
    description: str


class Setting(NamedTuple):
    key: str
    default: str
    # The options in the order a press on the web app's button goes through them.
    options: dict[str, Option]


SETTINGS = (
    Setting("manual_steps", "adaptive", {
        "never": Option("Never", "The agent takes every step it can: it merges, pushes and deploys the finished work."),
        "adaptive": Option("Adaptive", "The agent merges small, tested changes on your computer and leaves you the other merges, "
                                       "the pushes and the deploys."),
        "always": Option("Always", "You take each merge, push and deploy.")}),
)
SETTING_BY_KEY = {setting.key: setting for setting in SETTINGS}


class Invalid(ValueError):
    """A choice kulmine doesn't offer, or a configuration file that can't take it."""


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


def choices(folder: Path) -> dict:
    """The project's choices as its file holds them, by their key."""
    choice_by_key = read_config(folder).get("settings")
    return choice_by_key if isinstance(choice_by_key, dict) else {}


def chosen(key: str, folder: Path | str | None = None) -> str:
    """The option in force for the setting `key` in the project around `folder`, by default the current directory."""
    setting = SETTING_BY_KEY[key]
    try:
        option = choices(Path(folder or os.getcwd())).get(key)
    except (ValueError, OSError):
        return setting.default
    return option if isinstance(option, str) and option in setting.options else setting.default


def save(folder: Path, new_choice_by_key: dict[str, str | None]) -> dict[str, str | None]:
    """Write the project's choices and keep the rest of its configuration file: None takes a choice out of it. Returns the
    earlier choices, for an undo."""
    config = read_config(folder)
    earlier_choice_by_key = choices(folder)
    choice_by_key = {**earlier_choice_by_key, **new_choice_by_key}
    choice_by_key = {key: choice for key, choice in choice_by_key.items() if choice is not None}
    config.pop("settings", None)
    if choice_by_key:
        config["settings"] = choice_by_key
    write_config(folder, config)
    return {key: earlier_choice_by_key.get(key) for key in new_choice_by_key}


def choose(folder: Path, key: str, option: str) -> dict[str, str | None]:
    """Write the project's option for the setting `key`, and return the earlier choice. An option equal to the default leaves
    the file, so the project follows a later change of the default."""
    setting = SETTING_BY_KEY.get(key)
    if setting is None or option not in setting.options:
        raise Invalid(f"No setting {key!r} has the option {option!r}. Reload the page.")
    return save(folder, {key: None if option == setting.default else option})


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
