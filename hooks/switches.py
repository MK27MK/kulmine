"""The switches of kulmine: what a project disabled, from everything down to one file.

`app/architecture.json` is the tree: the layers, the parts of each and the pieces of each part, one file or a few that work
together. Every node has a switch, and the closest choice wins: a piece follows its own choice, else the one of its part, else
the one of its layer, else the one for everything. So a group that comes back on brings back its pieces as they were, and one
piece can stay on in a group that is off. The choices are under `settings` in `.kulmine/config.json` (`settings.py`), as `on` or
`off` under the key of a layer or a part in the tree, the path of a piece's file, or `all`.

- `protects` marks what guards the user's data and approvals. It follows its own choice alone: a group that goes off leaves it on.
- `also` lists the pieces of other parts that go off with a part the project disabled by name.
- A file inside a skill needs the skill, which leads the agent to it.
- `always_on` is the reason of a piece without a switch.

`KULMINE_STYLE=off` in the environment turns the keys of `KEYS_BY_VARIABLE` off in every project, whatever a project chose.

A hook asks `is_on(key)`. `run_hook.py` skips the scripts that are off, `guides/inject_guides.py` leaves out the guides,
`disabled/block_disabled_pieces.py` holds back the skills, the subagents and the files the agent opens, and `row/row_state.py`
tells the interface modules.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import settings

PLUGIN = Path(__file__).resolve().parents[1]
TREE = PLUGIN / "app" / "architecture.json"
ON, OFF = "on", "off"
ALL = "all"
KEYS_BY_VARIABLE = {"KULMINE_STYLE": (
    "part:manual-steps", "writing_checks", "hooks/instructions/show_harness_rules.py", "kb_notes", "hooks/kb/open_cloud_kb.py",
    "hooks/kb/require_page_terms.py", "commits", "commit_notes", "push_check", "hooks/chat/limit_questions.py",
    "hooks/guides/inject_guides.py", "hooks/guides/inject_languages.py", "hooks/guides/inject_tracker.py", "rules/judgment.md",
    "rules/replies.md", "rules/solutions.md")}


class Switch(NamedTuple):
    key: str
    # The group around it, "" for everything.
    group: str
    # The parts of other groups whose own choice turns it off too.
    also_off_with: tuple[str, ...] = ()
    needs: str = ""
    files: tuple[str, ...] = ()
    is_piece: bool = False
    is_protection: bool = False
    is_fixed: bool = False


def skill_of(file: str) -> str:
    """The `SKILL.md` of the skill a file belongs to, "" for a file outside the skills."""
    folder, _, rest = file.removeprefix("skills/").partition("/")
    return f"skills/{folder}/SKILL.md" if file.startswith("skills/") and rest else ""


def tree() -> dict[str, Switch]:
    """Each switch by its key, a group before its members. A broken file leaves kulmine on."""
    try:
        return read_tree(TREE.stat().st_mtime_ns)
    except (OSError, ValueError, KeyError):
        return {ALL: Switch(ALL, "")}


@lru_cache(maxsize=1)
def read_tree(modified_ns: int) -> dict[str, Switch]:
    """The tree of the file as it was at `modified_ns`: the web app runs on while an update changes it."""
    layers = json.loads(TREE.read_text(encoding="utf-8"))["layers"]
    parts = [part for layer in layers for part in layer["parts"]]
    switch_by_key = {ALL: Switch(ALL, "")}
    for layer in layers:
        switch_by_key[layer["key"]] = Switch(layer["key"], ALL)
        for part in layer["parts"]:
            switch_by_key[part["key"]] = Switch(part["key"], layer["key"], is_protection=part.get("protects", False))
            for piece in part["pieces"]:
                file = piece["file"]
                switch_by_key[file] = Switch(
                    file, part["key"], tuple(other["key"] for other in parts if file in other.get("also", ())),
                    skill_of(file) if skill_of(file) != file else "", (file, *piece.get("files", ())), is_piece=True,
                    is_protection=piece.get("protects", False), is_fixed="always_on" in piece)
    return switch_by_key


def owner_of(file: str) -> str:
    """The key of the piece a file of the plugin belongs to: the one that names it, else the skill around it. "" for none."""
    owner = next((switch.key for switch in tree().values() if file in switch.files), "")
    return owner or (skill_of(file) if skill_of(file) in tree() else "")


def switched_off_keys() -> dict[str, str]:
    """The environment variable that turns a switch off, by the key of the switch."""
    return {key: variable for variable, keys in KEYS_BY_VARIABLE.items() if os.environ.get(variable) == OFF for key in keys}


class Switches:
    """The state of every switch for the choices of one project."""

    def __init__(self, choice_by_key: dict) -> None:
        self.switch_by_key, self.variable_by_key = tree(), switched_off_keys()
        self.choice_by_key = {key: choice for key, choice in choice_by_key.items()
                              if key in self.switch_by_key and choice in (ON, OFF)}

    # ---- The states.
    def is_open(self, key: str) -> bool:
        """Whether the choices leave the switch on: its own, else the ones around it. Something it needs may still be off."""
        switch = self.switch_by_key[key]
        if switch.is_fixed or key in self.choice_by_key:
            return switch.is_fixed or self.choice_by_key[key] == ON
        return switch.is_protection or not switch.group or (
            self.is_open(switch.group) and not any(self.choice_by_key.get(part) == OFF for part in switch.also_off_with))

    def variable_of(self, key: str) -> str:
        """The environment variable that turns the switch off in every project, "" while none does."""
        while key and key not in self.variable_by_key:
            key = self.switch_by_key[key].group
        return self.variable_by_key.get(key, "")

    def is_on(self, key: str) -> bool:
        """Whether the piece acts, or the pieces that follow the group may act. A key outside the tree has no switch."""
        switch = self.switch_by_key.get(key)
        return switch is None or (self.is_open(key) and not self.variable_of(key) and (not switch.needs or self.is_on(switch.needs)))

    def cause_of(self, key: str) -> str:
        """The switch that turns off a piece or a group that is off: itself, one around it, or the skill it needs. "" when it is on
        or the environment turned it off."""
        switch = self.switch_by_key[key]
        if self.variable_of(key) or self.is_on(key):
            return ""
        if self.is_open(key):
            return switch.needs
        if self.choice_by_key.get(key) == OFF:
            return key
        return next((part for part in switch.also_off_with if self.choice_by_key.get(part) == OFF), "") or self.cause_of(switch.group)

    def members(self, key: str) -> Iterator[Switch]:
        """The switches inside a group, its subgroups included."""
        for switch in self.switch_by_key.values():
            group = switch.group
            while group and group != key:
                group = self.switch_by_key[group].group
            if group:
                yield switch

    def pieces(self, key: str) -> list[Switch]:
        """The pieces with a switch in a group, or the piece itself."""
        return [switch for switch in (self.switch_by_key[key], *self.members(key)) if switch.is_piece and not switch.is_fixed]

    def followers_outside(self, key: str) -> list[str]:
        """The pieces outside a group, or beside a piece, that go off with it: the files of a skill, and the ones of `also`."""
        after, own_keys = self.disabled(key), {piece.key for piece in self.pieces(key)}
        return [piece.key for piece in self.pieces(ALL)
                if piece.key not in own_keys and self.is_on(piece.key) and not after.is_on(piece.key)]

    # ---- The changes. Each returns the switches after it.
    def disabled(self, key: str) -> Switches:
        """Turn a switch off. In a group every piece goes off except the protections, also the ones the project had left on by
        name, while the ones it had disabled by name keep their choice for the day the group comes back."""
        choice_by_key = {**self.choice_by_key}
        followers = [key, *(member.key for member in self.members(key) if not self.is_protected(member)),
                     *(other.key for other in self.switch_by_key.values() if key in other.also_off_with)]
        for follower in followers:
            if choice_by_key.get(follower) == ON:
                del choice_by_key[follower]
        after = Switches(choice_by_key)
        return after.with_choice(key, OFF) if after.is_open(key) else after

    def enabled(self, key: str) -> Switches:
        """Turn a switch on. A group that is off gives each piece back its own choice. In a group that is on already, the pieces
        that are off come on. The skill a piece needs comes on with it, unless the project had disabled that skill, or a group
        around it other than everything, before the group."""
        after, is_group_back = self, not self.is_open(key) and not self.switch_by_key[key].is_piece
        if self.is_open(key):
            for member in self.members(key):
                if after.choice_by_key.get(member.key) == OFF:
                    after = after.without_choice(member.key)
            for piece in self.pieces(key):
                if not after.is_open(piece.key):
                    after = after.with_choice(piece.key, ON)
        else:
            after = after.without_choice(key)
            if not after.is_open(key):
                after = after.with_choice(key, ON)
        for piece in self.pieces(key):
            is_waiting = piece.needs and after.is_open(piece.key) and not after.is_on(piece.needs)
            if is_waiting and not (is_group_back and after.cause_of(piece.needs) != ALL):
                after = after.enabled(piece.needs)
        return after

    def is_protected(self, switch: Switch) -> bool:
        """Whether the switch is a protection, or belongs to one."""
        return switch.is_protection or bool(switch.group) and self.is_protected(self.switch_by_key[switch.group])

    def with_choice(self, key: str, choice: str) -> Switches:
        return Switches({**self.choice_by_key, key: choice})

    def without_choice(self, key: str) -> Switches:
        return Switches({other: choice for other, choice in self.choice_by_key.items() if other != key})


def of_project(folder: Path | str | None = None) -> Switches:
    """The switches of the project around `folder`, by default the current directory. An unreadable file leaves kulmine on."""
    try:
        return Switches(settings.choices(Path(folder or os.getcwd())))
    except (ValueError, OSError):
        return Switches({})


def is_on(key: str, folder: Path | str | None = None) -> bool:
    """Whether the piece, the part or the layer with this key is on in the project around `folder`, by default the current
    directory."""
    return of_project(folder).is_on(key)


def turn(folder: Path, key: str, is_on: bool) -> dict[str, str | None]:
    """Turn a switch of the project on or off, and return its earlier choices, for an undo."""
    if key not in tree() or tree()[key].is_fixed:
        raise settings.Invalid(f"kulmine has no switch {key!r}. Reload the page.")
    before = Switches(settings.choices(folder))
    after = before.enabled(key) if is_on else before.disabled(key)
    return settings.save(folder, {changed_key: after.choice_by_key.get(changed_key)
                                  for changed_key in {**before.choice_by_key, **after.choice_by_key}
                                  if before.choice_by_key.get(changed_key) != after.choice_by_key.get(changed_key)})


def put_back(folder: Path, earlier_choice_by_key: dict) -> dict[str, str | None]:
    """Write back the choices an undo restores, and return the ones they replace, for the redo."""
    for key, choice in earlier_choice_by_key.items():
        options = settings.SETTING_BY_KEY[key].options if key in settings.SETTING_BY_KEY else (ON, OFF) if key in tree() else ()
        if not options or choice is not None and choice not in options:
            raise settings.Invalid(f"kulmine has no choice {choice!r} for {key!r}. Reload the page.")
    return settings.save(folder, earlier_choice_by_key)
