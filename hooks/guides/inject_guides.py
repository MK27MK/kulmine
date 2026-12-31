#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the files of `rules/` an agent needs before a hook can speak.

A guide the project disabled stays out (`hooks/switches.py`). A guide may hold sections for different choices of a project, and
the agent gets the ones of its own (`without_sections`): the project's choice on manual steps (`MANUAL_STEPS`), and in the guide
on solutions (`SOLUTIONS`) long-term work or a minimum viable product. The Scale section of the project's `PRODUCT.md` takes the
place of both. It comes from here even where `CLAUDE.md` imports the file, because Claude Code starts some subagents, such as
Plan, without `CLAUDE.md`.

- `SessionStart` injects the guides into the main session, at start and again after a compaction. In a cloud session it also
  puts the `kulmine` command, which the guides name, on the PATH of the shell.
- `SubagentStart` injects the guides into every subagent, which has a system prompt of its own.
- `UserPromptSubmit` tells an open session about each guide the user turned on or off, and about another choice on manual steps.
  The state of a guide a session last heard is in `<guide>/<session>` in the plugin's data folder.

The arguments name the groups of guides to bring (`GUIDES_BY_GROUP`), by default `rules` and, with a message, `steps` too. Several
hooks share the text because Claude Code shows the agent only the beginning of a text past 10,000 characters. The guides fit an
agent: the ones on commits and on manual steps go to the main session alone, which reports the work to the user, and the ones on
replies to the main session, and in a cloud session (`CLAUDE_CODE_REMOTE`) to the subagents too.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Collection
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hooks"))
sys.path.insert(0, str(ROOT / "skills" / "self-improvement" / "instructing-agents" / "scripts"))
import settings  # noqa: E402
import switches  # noqa: E402
from hook_rules import COMMITS, NAMING, REPLIES, WRITING, source_text, without_ids  # noqa: E402
from repository import checkout  # noqa: E402

JUDGMENT = "rules/judgment.md"
KB = "rules/kb.md"
SOLUTIONS = "rules/solutions.md"
# The sections of `SOLUTIONS` a project chooses between. MVP comes from `settings.solutions` in `.kulmine/config.json`, an
# option older than `PRODUCT.md`.
LONG_TERM, MVP = "Long term", "Minimum viable product"
MVP_ORIGIN = ("The project chose \"Minimum viable product\" with `settings.solutions` in `.kulmine/config.json`, and it holds "
              "until its `PRODUCT.md` has a `## Scale` section. Tell the user once, in one line, that "
              "`kulmine:config` writes that section with it.")
SCALE = "The project's own rules on the scale to build for, from its `PRODUCT.md`:\n\n{section}"
SCALE_LIMIT = 2_000
MANUAL_STEPS = "rules/manual-steps.md"
# The section of `MANUAL_STEPS` for the choices that give the agent merges to make.
MERGES = "Merges you make"
COMMENT = re.compile(r"<!--.*?-->", re.S)
GUIDES_BY_GROUP = {"rules": (JUDGMENT, SOLUTIONS, KB, COMMITS), "steps": (MANUAL_STEPS,), "chat": (REPLIES,), "writing": (WRITING, NAMING)}
# The folder with the state of a guide each session last heard, where it differs from the name of the guide.
MEMORY_BY_GUIDE = {COMMITS: "commits", KB: "kb_notes", MANUAL_STEPS: "manual_steps"}
TURNED_ON = "The user enabled these rules of kulmine for this project. Follow them from this message on.\n\n{guides}"
TURNED_OFF = ("The user disabled these guides of kulmine for this project: {titles}. From this message on, work as if you had never "
              "read them.{advice}")
COMMITS_OFF = " Commit only when the user asks."
MANUAL_STEPS_CHANGED = ("The user changed who takes the manual steps of this project. From this message on, the rules below "
                        "replace the earlier ones.\n\n{guide}")
DISABLED_NAMES = ("The user disabled these pieces of kulmine for this project: {names}. Where a guide names one, do the work without "
                  "it.")
IS_CLOUD_SESSION = os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def text(guide: str) -> str:
    """The text of a guide, given as a source (`hooks/hook_rules.py`), as the agent reads it."""
    return without_ids(source_text(guide))


def without_sections(guide: str, headings: Collection[str]) -> str:
    """The text of a guide without its sections under `headings`, the ones for a choice other than the project's."""
    introduction, *sections = re.split(r"^(?=## )", text(guide), flags=re.M)
    return "".join([introduction, *(section for section in sections
                                    if section.partition("\n")[0].removeprefix("## ") not in headings)]).strip()


def scale_section(folder: Path) -> str:
    """The Scale section of the `PRODUCT.md` of the project around `folder`, which says how much to build ahead of growth,
    with the headings under it, or "" when it holds only questions the user has still to answer, or nothing."""
    # Every message of the user starts this script too, and none of them needs the module.
    import approvals
    root = checkout(str(folder)) or settings.project(folder)
    try:
        source = (root / "PRODUCT.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    sections = approvals.sections(source)
    # A title, with its one `#`, is the product's name.
    key = next((section.key for section in sections
                if section.heading.casefold() == "scale" and section.text.startswith("##")), None)
    texts = [section.text for section in sections
             if key and (section.key == key or section.key.startswith(key + approvals.SEPARATOR))]
    has_words = any("\n" in approvals.OPEN_QUESTION.sub("", COMMENT.sub("", text)).strip() for text in texts)
    return "\n\n".join(texts) if has_words else ""


def has_chosen_mvp(folder: Path) -> bool:
    """Whether the project's configuration still holds the choice of MVP."""
    try:
        choice_by_key = settings.read_config(folder).get("settings")
    except (OSError, settings.Invalid):
        return False
    return isinstance(choice_by_key, dict) and choice_by_key.get("solutions") == "mvp"


def solutions_rules(folder: Path, is_main_session: bool) -> list[str]:
    """The guide on solutions with the project's choice on how much to build: its own rules, or a section of the guide."""
    scale = scale_section(folder)
    if len(scale) > SCALE_LIMIT:
        scale = f"{scale[:SCALE_LIMIT]}… (the rest is in `PRODUCT.md`)"
    if scale:
        return [without_sections(SOLUTIONS, (LONG_TERM, MVP)), SCALE.format(section=scale)]
    if not has_chosen_mvp(folder):
        return [without_sections(SOLUTIONS, (MVP,))]
    return [without_sections(SOLUTIONS, (LONG_TERM,)), *([MVP_ORIGIN] if is_main_session else [])]


def steps_rules(option: str) -> str:
    """The rules on manual steps with the sections for the choice `option`."""
    label_by_option = {name: labelled.label for name, labelled in settings.SETTING_BY_KEY["manual_steps"].options.items()}
    other_choices = {label for name, label in label_by_option.items() if name != option}
    return without_sections(MANUAL_STEPS, other_choices | ({MERGES} if option == "always" else set()))


def guide_texts(guide: str, folder: Path, is_main_session: bool) -> list[str]:
    """The texts an agent gets for a guide that is on, none for a guide that is not for this agent."""
    if guide == SOLUTIONS:
        return solutions_rules(folder, is_main_session)
    if guide == MANUAL_STEPS:
        return [steps_rules(settings.chosen("manual_steps", folder))] if is_main_session else []
    if guide == COMMITS and not (is_main_session and checkout(str(folder))) or guide == REPLIES and not (is_main_session or IS_CLOUD_SESSION):
        return []
    return [text(guide)]


def disabled_names(folder: Path) -> str:
    """The disabled skills, subagents and files a guide may send the agent to, as a sentence; "" without any."""
    project_switches = switches.of_project(folder)
    names = [f"`kulmine:{Path(key).parent.name}`" if key.endswith("/SKILL.md") else f"`kulmine:{Path(key).stem}`" if key.startswith("agents/")
             else f"`{key}`" for key in switches.tree() if key.startswith(("skills/", "agents/")) and not project_switches.is_on(key)]
    return DISABLED_NAMES.format(names=", ".join(names)) if names else ""


def rules(folder: Path, is_main_session: bool = False, groups: Collection[str] = ("rules",)) -> str:
    """The guides of the groups an agent gets in the project around `folder`."""
    project_switches = switches.of_project(folder)
    texts = [part for group in groups for guide in GUIDES_BY_GROUP[group] if project_switches.is_on(guide)
             for part in guide_texts(guide, folder, is_main_session)]
    names = disabled_names(folder) if texts and "rules" in groups else ""
    return "\n\n".join(filter(None, (*texts, names)))


def states(folder: Path, groups: Collection[str]) -> dict[str, str]:
    """The state of each guide of the groups: `on`, `off`, or for the one on manual steps the project's choice."""
    project_switches = switches.of_project(folder)
    return {guide: switches.OFF if not project_switches.is_on(guide) else settings.chosen("manual_steps", folder) if guide == MANUAL_STEPS
            else switches.ON for group in groups for guide in GUIDES_BY_GROUP[group]}


def news(folder: Path, session: str, groups: Collection[str]) -> str:
    """The words that bring to an open session the guides the user turned on or off since it last heard, "" without any."""
    state_by_guide = {guide: state for guide, state in states(folder, groups).items()
                      if state != heard(session, guide) and remember(session, guide, state)}
    if not checkout(str(folder)):
        state_by_guide.pop(COMMITS, None)
    texts = []
    if state_by_guide.get(MANUAL_STEPS, switches.OFF) != switches.OFF:
        texts.append(MANUAL_STEPS_CHANGED.format(guide=steps_rules(state_by_guide[MANUAL_STEPS])))
        del state_by_guide[MANUAL_STEPS]
    guides_off = [guide for guide, state in state_by_guide.items() if state == switches.OFF]
    guides_on = [part for guide in state_by_guide if guide not in guides_off for part in guide_texts(guide, folder, is_main_session=True)]
    if guides_off:
        titles = ", ".join(f'"{text(guide).partition(chr(10))[0].removeprefix("# ")}"' for guide in guides_off)
        texts.append(TURNED_OFF.format(titles=titles, advice=COMMITS_OFF if COMMITS in guides_off else ""))
    if guides_on:
        texts.append(TURNED_ON.format(guides="\n\n".join(guides_on)))
    return "\n\n".join(texts)


def heard_file(session: str, guide: str) -> Path:
    """The file with the state of the guide the session last heard."""
    data_folder = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data_folder / MEMORY_BY_GUIDE.get(guide, Path(guide).stem) / re.sub(r"[^\w-]", "_", session)


def heard(session: str, guide: str) -> str:
    try:
        return heard_file(session, guide).read_text(encoding="utf-8")
    except OSError:
        return settings.SETTING_BY_KEY["manual_steps"].default if guide == MANUAL_STEPS else switches.ON


def remember(session: str, guide: str, state: str) -> bool:
    """Whether the state the session heard was saved: one that can't be saved would be injected on every message."""
    try:
        heard_file(session, guide).parent.mkdir(parents=True, exist_ok=True)
        heard_file(session, guide).write_text(state, encoding="utf-8")
    except OSError:
        return False
    return True


def put_command_on_path() -> None:
    """Put `bin/kulmine` of this copy on the PATH of the session's shell commands."""
    environment_file = os.environ.get("CLAUDE_ENV_FILE")
    if environment_file:
        with open(environment_file, "a", encoding="utf-8") as environment:
            environment.write(f'export PATH="{ROOT / "bin"}:$PATH"\n')


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        event, session = payload.get("hook_event_name", ""), str(payload.get("session_id") or "")
        folder = Path(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError, AttributeError):
        return
    groups = sys.argv[1:] or (["rules", "steps"] if event == "UserPromptSubmit" else ["rules"])
    if event == "SubagentStart":
        guides = rules(folder, groups=groups)
    elif event == "SessionStart":
        guides = rules(folder, is_main_session=True, groups=groups)
        if IS_CLOUD_SESSION and "rules" in groups:
            put_command_on_path()
        for guide, state in states(folder, groups).items():
            remember(session, guide, state)
    elif event == "UserPromptSubmit":
        guides = news(folder, session, groups)
    else:
        return
    if not guides:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
