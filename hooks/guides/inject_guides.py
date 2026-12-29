#!/usr/bin/env python3
"""Put kulmine's guides in the agent's context: the rules no hook can check, the chat rules and the ones on commits.

A rule a hook can check lives in that hook's `rules.md`. The guides are the files in `rules/`, which govern the agent's
work and decisions. A guide that only serves a part the project turned off stays out (`guides` in `hooks/settings.py`). The
Scale section of the project's `PRODUCT.md` takes the place of the guide on solutions (`SOLUTIONS`). It comes from here even
where `CLAUDE.md` imports the file, because Claude Code starts some subagents, such as Plan, without `CLAUDE.md`.

- `SessionStart` injects them into the main session, at start and again after a compaction. The rules on commits
  (`COMMITS`) come along in a git repository whose project keeps them on, so the agent commits before the Stop hook asks.
  In a cloud session it also puts the `kulmine` command, which the guides name, on the PATH of the shell.
- `SubagentStart` injects the guides into every subagent, which has a system prompt of its own.
- `UserPromptSubmit` brings the user's switch of a setting (`SWITCHED_KEYS`) to an open session, which holds the guide of
  the earlier choice. The choice a session last heard is in `<setting>/<session>` in the plugin's data folder.

With the argument `steps`, a second hook on `SessionStart` injects the rules on manual steps, such as merges and pushes
(`MANUAL_STEPS`), with the section of the project's choice. Only the main session gets them: it reports the work to the user.

Two more hooks on the first two events inject the rules the model checks hold. With the argument `chat` the main session gets
the chat rules (`CHAT`): the Stop hook reads every final reply against them, and an agent that writes the reply without having
read them gets it sent back on most turns. In a cloud session (`CLAUDE_CODE_REMOTE`), where those checks do not run, every
agent gets the chat rules up front, and with the argument `writing` the ones on texts and names (`WRITING`, `CODING`) too.
Several hooks share the text because Claude Code shows the agent only the beginning of a text past 10,000 characters.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hooks"))
sys.path.insert(0, str(ROOT / "skills" / "self-improvement" / "instructing-agents" / "scripts"))
import settings  # noqa: E402
from hook_rules import CHAT, CODING, COMMITS, WRITING, source_text, without_ids  # noqa: E402
from repository import checkout  # noqa: E402

RULES = ROOT / "rules"
KB = RULES / "kb.md"
SOLUTIONS = RULES / "solutions.md"
# The rules of a project that chose MVP in `settings.solutions` of `.kulmine/config.json`, an option older than `PRODUCT.md`.
MVP = ROOT / "skills" / "config" / "mvp.md"
MVP_ORIGIN = ("The project chose these rules on solutions with `settings.solutions` in `.kulmine/config.json`, and they hold "
              "until its `PRODUCT.md` has a `## Scale` section. Tell the user once, in one line, that "
              "`kulmine:config` writes that section with them.")
SCALE = "# Solutions\n\nThe project's own rules, from its `PRODUCT.md`:\n\n{section}"
SCALE_LIMIT = 2_000
MANUAL_STEPS = RULES / "manual-steps.md"
# The section of `MANUAL_STEPS` for the choices that give the agent merges to make.
MERGES = "Merges you make"
COMMENT = re.compile(r"<!--.*?-->", re.S)
# The settings whose switch reaches an open session with the user's next message.
SWITCHED_KEYS = ("commits", "kb_notes", "manual_steps")
TURNED_ON = "The user turned {part} on for this project. From this message on, follow the rules below.\n\n{guide}"
COMMITS_OFF = "The user turned commits off for this project. From this message on, commit only when the user asks."
MANUAL_STEPS_CHANGED = ("The user changed who takes the manual steps of this project. From this message on, the rules below "
                        "replace the earlier ones.\n\n{guide}")
IS_CLOUD_SESSION = os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def text(guide: Path | str) -> str:
    """The text of a guide, given by its file, or of some rules of the hooks, given as a source (`hooks/hook_rules.py`)."""
    return without_ids(source_text(guide)) if isinstance(guide, str) else guide.read_text(encoding="utf-8").strip()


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
    """Whether the project's configuration still holds the choice of MVP (`MVP`)."""
    try:
        choice_by_key = settings.read_config(folder).get("settings")
    except (OSError, settings.Invalid):
        return False
    return isinstance(choice_by_key, dict) and choice_by_key.get("solutions") == "mvp"


def solutions_rules(folder: Path, is_main_session: bool) -> list[str]:
    """The rules on how much to build: the project's own, or kulmine's."""
    scale = scale_section(folder)
    if len(scale) > SCALE_LIMIT:
        scale = f"{scale[:SCALE_LIMIT]}… (the rest is in `PRODUCT.md`)"
    if scale:
        return [SCALE.format(section=scale)]
    if not has_chosen_mvp(folder):
        return [text(SOLUTIONS)]
    return [text(MVP), MVP_ORIGIN] if is_main_session else [text(MVP)]


def steps_rules(option: str) -> str:
    """The rules on manual steps with the sections for the choice `option`, or "" while the environment turns them off."""
    if option == settings.OFF:
        return ""
    headings = {settings.SETTING_BY_KEY["manual_steps"].options[option], *([] if option == "always" else [MERGES])}
    introduction, *sections = re.split(r"^(?=## )", text(MANUAL_STEPS), flags=re.M)
    return "".join([introduction, *(section for section in sections
                                    if section.partition("\n")[0].removeprefix("## ") in headings)]).strip()


def rules(folder: Path, is_main_session: bool = False) -> str:
    """Every guide for the project around `folder` but the one on manual steps, and in the main session the rules on
    commits."""
    guides = [text(guide) for guide in sorted(RULES.glob("*.md"))
              if guide not in (SOLUTIONS, MANUAL_STEPS) and not settings.is_file_off(f"rules/{guide.name}", folder)]
    guides += solutions_rules(folder, is_main_session)
    if is_main_session and settings.is_on("commits", folder) and checkout(str(folder)):
        guides.append(text(COMMITS))
    return "\n\n".join(guides)


def new_guide(key: str, option: str, folder: Path) -> str:
    """The words that bring the user's new choice for the setting `key` to an open session, or "" when it needs none."""
    if key == "kb_notes":
        # Turned off, the KB stops reaching the session, and its guide has nothing left to act on.
        return TURNED_ON.format(part="their KB", guide=text(KB)) if option == settings.ON else ""
    if key == "manual_steps":
        return MANUAL_STEPS_CHANGED.format(guide=steps_rules(option))
    if not checkout(str(folder)):
        return ""
    return TURNED_ON.format(part="commits", guide=text(COMMITS)) if option == settings.ON else COMMITS_OFF


def heard_file(session: str, key: str) -> Path:
    """The file with the choice for the setting `key` the session last heard."""
    data_folder = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine")
    return data_folder / key / re.sub(r"[^\w-]", "_", session)


def heard(session: str, key: str) -> str:
    try:
        return heard_file(session, key).read_text(encoding="utf-8")
    except OSError:
        return settings.SETTING_BY_KEY[key].default


def remember(session: str, key: str, option: str) -> bool:
    """Whether the choice the session heard was saved: a choice that can't be saved would be injected on every message."""
    try:
        heard_file(session, key).parent.mkdir(parents=True, exist_ok=True)
        heard_file(session, key).write_text(option, encoding="utf-8")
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
    option_by_key = {key: settings.chosen(key, folder) for key in SWITCHED_KEYS}
    if sys.argv[1:] == ["chat"]:
        guides = text(CHAT) if IS_CLOUD_SESSION or event == "SessionStart" else ""
    elif sys.argv[1:] == ["writing"]:
        guides = "\n\n".join(map(text, (WRITING, CODING))) if IS_CLOUD_SESSION else ""
    elif sys.argv[1:] == ["steps"]:
        guides = steps_rules(option_by_key["manual_steps"])
    elif event == "SubagentStart":
        guides = rules(folder)
    elif event == "SessionStart":
        guides = rules(folder, is_main_session=True)
        if IS_CLOUD_SESSION:
            put_command_on_path()
        for key, option in option_by_key.items():
            remember(session, key, option)
    elif event == "UserPromptSubmit":
        guides = "\n\n".join(filter(None, (new_guide(key, option, folder) for key, option in option_by_key.items()
                                           if option != heard(session, key) and remember(session, key, option))))
    else:
        return
    if not guides:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": guides}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
