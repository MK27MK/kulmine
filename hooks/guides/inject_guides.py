#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the files of `rules/` an agent needs before a hook can speak.

A guide the project disabled stays out (`hooks/switches.py`). A guide may hold sections for different choices of a project, and
the agent gets the ones of its own (`without_sections`): the project's choice on manual steps (`MANUAL_STEPS`) and on the place of
the commits (`COMMITS`), both from `hooks/settings.py`, and in the guide on solutions (`SOLUTIONS`) long-term work or a minimum
viable product. The Scale section of the project's `PRODUCT.md` takes the place of both. It comes from here even where `CLAUDE.md`
imports the file, because Claude Code starts some subagents, such as Plan, without `CLAUDE.md`.

- `SessionStart` injects the guides into the main session, at start and again after a compaction or when the user resumes it. The
  conversation then still holds the earlier texts, so the session also hears the changes since. In a cloud session the hook also
  puts the `kulmine` command, which the guides name, on the PATH of the shell.
- `SubagentStart` injects the guides into every subagent, which has a system prompt of its own.
- `UserPromptSubmit` tells an open session about each guide, skill, subagent or file inside a skill the user turned on or off, and
  about another choice on manual steps or on the place of the commits. `hooks/session_memory.py` holds the state the session last
  heard.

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
import session_memory  # noqa: E402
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
SETTING_BY_GUIDE = {setting.guide: setting for setting in settings.SETTINGS}
MANUAL_STEPS = settings.SETTING_BY_KEY["manual_steps"].guide
# The section of `MANUAL_STEPS` for the choices that give the agent merges to make.
MERGES = "Merges you make"
COMMENT = re.compile(r"<!--.*?-->", re.S)
GUIDES_BY_GROUP = {"rules": (JUDGMENT, SOLUTIONS, KB, COMMITS), "steps": (MANUAL_STEPS,), "chat": (REPLIES,), "writing": (WRITING, NAMING)}
# The name of the memory with the state of a guide each session last heard, where it differs from the name of the guide.
MEMORY_BY_GUIDE = {COMMITS: "commits", KB: "kb_notes", MANUAL_STEPS: "manual_steps"}
TURNED_ON = "The user enabled these rules of kulmine for this project. Follow them from this message on.\n\n{guides}"
TURNED_OFF = ("The user disabled these guides of kulmine for this project: {titles}. From this message on, work as if you had never "
              "read them.{advice}")
COMMITS_OFF = " Commit only when the user asks."
CHOICE_CHANGED = "The user changed {subject} of this project. From this message on, the rules below replace the earlier ones.\n\n{guide}"
SUBJECT_BY_GUIDE = {MANUAL_STEPS: "who takes the manual steps", COMMITS: "the rules on the commits"}
PIECES_OFF = ("The user disabled these pieces of kulmine for this project: {names}. Where a guide names one, do the work without "
              "it.")
PIECES_ON = ("The user enabled these pieces of kulmine for this project: {names}. From this message on they work again, whatever you "
             "read before: start each skill for the tasks in its description, as if it had never been disabled.")
OTHER_PIECES_ON = "Every{other} piece of kulmine is enabled, also one this conversation calls disabled."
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


def chosen_rules(guide: str, option: str) -> str:
    """The text of a guide of `SETTING_BY_GUIDE` with the sections for the choice `option`."""
    other_choices = {labelled.label for name, labelled in SETTING_BY_GUIDE[guide].options.items() if name != option}
    return without_sections(guide, other_choices | ({MERGES} if guide == MANUAL_STEPS and option == "always" else set()))


def guide_texts(guide: str, folder: Path, is_main_session: bool) -> list[str]:
    """The texts an agent gets for a guide that is on, none for a guide that is not for this agent."""
    if guide == SOLUTIONS:
        return solutions_rules(folder, is_main_session)
    if guide == MANUAL_STEPS and not is_main_session or guide == COMMITS and not (is_main_session and checkout(str(folder))):
        return []
    if guide == REPLIES and not (is_main_session or IS_CLOUD_SESSION):
        return []
    return [chosen_rules(guide, settings.chosen(SETTING_BY_GUIDE[guide].key, folder)) if guide in SETTING_BY_GUIDE else text(guide)]


def disabled_pieces(folder: Path) -> set[str]:
    """The keys of the disabled skills, subagents and files inside a skill: the pieces a guide or Claude Code's own list may send the
    agent to."""
    project_switches = switches.of_project(folder)
    return {key for key in switches.tree() if key.startswith(("skills/", "agents/")) and not project_switches.is_on(key)}


def told_pieces(sentence: str, keys: Collection[str]) -> list[str]:
    """The sentence with the names of the pieces, as the agent knows them; nothing without any."""
    names = [f"`kulmine:{Path(key).parent.name}`" if key.endswith("/SKILL.md") else f"`kulmine:{Path(key).stem}`"
             if key.startswith("agents/") else f"`{key}`" for key in switches.tree() if key in keys]
    return [sentence.format(names=", ".join(names))] if names else []


def rules(folder: Path, is_main_session: bool = False, groups: Collection[str] = ("rules",), told_guides: Collection[str] = ()) -> str:
    """The guides of the groups an agent gets in the project around `folder`, without the ones `told_guides` names."""
    project_switches = switches.of_project(folder)
    texts = [part for group in groups for guide in GUIDES_BY_GROUP[group] if guide not in told_guides and project_switches.is_on(guide)
             for part in guide_texts(guide, folder, is_main_session)]
    return "\n\n".join([*texts, *(told_pieces(PIECES_OFF, disabled_pieces(folder)) if texts and "rules" in groups else [])])


def states(folder: Path, groups: Collection[str]) -> dict[str, str]:
    """The state of each guide of the groups: `on`, `off`, or for one of `SETTING_BY_GUIDE` the project's choice."""
    project_switches = switches.of_project(folder)
    return {guide: switches.OFF if not project_switches.is_on(guide) else settings.chosen(SETTING_BY_GUIDE[guide].key, folder)
            if guide in SETTING_BY_GUIDE else switches.ON for group in groups for guide in GUIDES_BY_GROUP[group]}


def memory_of(guide: str) -> str:
    return MEMORY_BY_GUIDE.get(guide, Path(guide).stem)


def default_state(guide: str) -> str:
    """The state of the guide every project starts with."""
    return SETTING_BY_GUIDE[guide].default if guide in SETTING_BY_GUIDE else switches.ON


def recalled_state(session: str, guide: str) -> str | None:
    """The state of the guide the session last heard, None for a session without a memory of it. A session older than the setting
    of a guide remembers `on`, when the guide said the same as its default option."""
    state = session_memory.recall(session, memory_of(guide))
    return default_state(guide) if state == switches.ON else state


def guide_news(folder: Path, state_by_guide: dict[str, str]) -> list[str]:
    """The words that bring to a session the guides that changed, with their new states."""
    changed_state_by_guide = {guide: state for guide, state in state_by_guide.items() if guide != COMMITS or checkout(str(folder))}
    texts = []
    for guide in SETTING_BY_GUIDE:
        if changed_state_by_guide.get(guide, switches.OFF) != switches.OFF:
            option = changed_state_by_guide.pop(guide)
            texts.append(CHOICE_CHANGED.format(subject=SUBJECT_BY_GUIDE[guide], guide=chosen_rules(guide, option)))
    guides_off = [guide for guide, state in changed_state_by_guide.items() if state == switches.OFF]
    guides_on = [part for guide in changed_state_by_guide if guide not in guides_off for part in guide_texts(guide, folder, is_main_session=True)]
    if guides_off:
        titles = ", ".join(f'"{text(guide).partition(chr(10))[0].removeprefix("# ")}"' for guide in guides_off)
        texts.append(TURNED_OFF.format(titles=titles, advice=COMMITS_OFF if COMMITS in guides_off else ""))
    if guides_on:
        texts.append(TURNED_ON.format(guides="\n\n".join(guides_on)))
    return texts


def message_texts(folder: Path, session: str, groups: Collection[str]) -> list[str]:
    """The guides and the pieces the user turned on or off since an open session last heard."""
    texts = guide_news(folder, {guide: state for guide, state in states(folder, groups).items()
                                if state != (recalled_state(session, guide) or default_state(guide))
                                and session_memory.remember(session, memory_of(guide), state)})
    off_keys, known_keys = disabled_pieces(folder), session_memory.known_disabled_pieces(session) or set()
    if "rules" in groups and off_keys != known_keys and session_memory.remember_disabled_pieces(session, off_keys):
        texts += told_pieces(PIECES_OFF, off_keys - known_keys) + told_pieces(PIECES_ON, known_keys - off_keys)
    return texts


def start_texts(folder: Path, session: str, groups: Collection[str], source: str) -> list[str]:
    """The guides for a session that starts. One that goes on from an earlier conversation also hears the changes since: a resumed or
    compacted session has a memory, and a copy of another session (`fork`) none, so it hears the whole state."""
    state_by_guide, off_keys = states(folder, groups), disabled_pieces(folder)
    is_copy, goes_on = source == "fork", source in ("resume", "compact")
    known_keys = session_memory.known_disabled_pieces(session) if goes_on else None
    changed_state_by_guide = {guide: state for guide, state in state_by_guide.items() if (
        is_copy and state == switches.OFF or goes_on and recalled_state(session, guide) not in (None, state))}
    guides = rules(folder, is_main_session=True, groups=groups, told_guides=changed_state_by_guide)
    texts = [guides, *guide_news(folder, changed_state_by_guide)]
    if "rules" in groups:
        if not guides and (is_copy or known_keys is not None):
            texts += told_pieces(PIECES_OFF, off_keys - (known_keys or set()))
        texts += [OTHER_PIECES_ON.format(other=" other" if off_keys else "")] if is_copy else told_pieces(PIECES_ON, (known_keys or set()) - off_keys)
        session_memory.remember_disabled_pieces(session, off_keys)
    for guide, state in state_by_guide.items():
        session_memory.remember(session, memory_of(guide), state)
    return texts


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
        texts = [rules(folder, groups=groups)]
    elif event == "SessionStart":
        texts = start_texts(folder, session, groups, str(payload.get("source") or ""))
        if IS_CLOUD_SESSION and "rules" in groups:
            put_command_on_path()
    elif event == "UserPromptSubmit":
        texts = message_texts(folder, session, groups)
    else:
        return
    guides = "\n\n".join(filter(None, texts))
    if not guides:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
