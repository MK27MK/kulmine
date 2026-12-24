"""The map of kulmine for the web app's Architecture screen: its layers, the parts of each layer, the files behind each
part and the moments of a Claude Code session in which each file acts.

`architecture.json` holds the words. Code computes the rest, so the map can't drift from the plugin: the moments and the
tools of a hook come from `hooks/hooks.json` and from the scripts `hooks/stop/end_turn.py` runs, the files of a skill from its
folder, the person or agent that starts a skill from its frontmatter, and the parts the project turned off from
`hooks/settings.py`. `test_architecture.py` fails when the map misses a file of the plugin.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
for scripts in (PLUGIN / "hooks", PLUGIN / "hooks" / "stop"):
    sys.path.insert(0, str(scripts))
import end_turn  # noqa: E402
import settings  # noqa: E402

WORDS = HERE / "architecture.json"
HOOK_SCRIPT = re.compile(r'run_hook\.py" "([^"]+)"')
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---", re.S)
# A matcher for one tool, whichever server gives it.
ONE_TOOL = re.compile(r"\^mcp__\.\*__(\w+)\$")
# Claude Code fires `PostToolUseFailure` after a failed command and `PostToolUse` after the others: the map shows one moment.
MOMENT_BY_EVENT = {"PostToolUseFailure": "PostToolUse"}


def tool_names(matcher: str) -> list[str]:
    """The names in a hook's matcher, for a person to read: a pattern over the tools of Linear's server is "Linear"."""
    one_tool = ONE_TOOL.fullmatch(matcher)
    if "mcp__" in matcher and not one_tool:
        return ["Linear"]
    return [one_tool[1]] if one_tool else [name for name in matcher.strip("^$").split("|") if name]


def hook_moments() -> dict[str, dict[str, list[str]]]:
    """Each hook script, by its path in the plugin, with the moments it runs in and the tools it waits for in each. The
    scripts the Stop hook runs count as its own moments."""
    tools_by_moment_by_file: dict[str, dict[str, list[str]]] = {}
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    for event, entries in hooks.items():
        moment = MOMENT_BY_EVENT.get(event, event)
        for entry in entries:
            for hook in entry["hooks"]:
                script = HOOK_SCRIPT.search(hook["command"])
                if script is None:
                    continue
                tools = tools_by_moment_by_file.setdefault(f"hooks/{script[1]}", {}).setdefault(moment, [])
                tools.extend(name for name in tool_names(entry.get("matcher", "")) if name not in tools)
    for script in end_turn.CHECK_SCRIPTS:
        tools_by_moment_by_file.setdefault(f"hooks/{script}", {}).setdefault("Stop", [])
    return tools_by_moment_by_file


def is_started_by_user(skill: Path) -> bool:
    """Whether only the user starts the skill, with its slash command."""
    frontmatter = FRONTMATTER.match(skill.read_text(encoding="utf-8"))
    return bool(frontmatter and re.search(r"^disable-model-invocation:\s*true\s*$", frontmatter[1], re.M))


def skill_files(skill: Path) -> list[str]:
    """The files of the skill's folder, its instructions first, without its tests."""
    files = [file for file in sorted(skill.parent.rglob("*")) if file.is_file() and file != skill
             and "__pycache__" not in file.parts and not file.name.startswith((".", "test_"))]
    return [str(file.relative_to(PLUGIN)) for file in (skill, *files)]


def described_piece(words: dict, tools_by_moment_by_file: dict[str, dict[str, list[str]]], root: Path) -> dict:
    """One file of a part, with its kind, its name, the files that go with it and the moments it acts in, in the order of
    the hooks: `snapshot` puts them in that of the session."""
    file, name, files = words["file"], words.get("name"), [words["file"], *words.get("files", [])]
    solutions = settings.chosen("solutions", root)
    if file.startswith("rules/solutions/") and solutions != settings.OFF:
        file = f"rules/solutions/{solutions}.md"
        files.sort(key=lambda guide: guide != file)
    tools_by_moment = tools_by_moment_by_file.get(file) or {moment: [] for moment in words.get("at", {})}
    if file.endswith("/SKILL.md"):
        kind, name = "skill", Path(file).parent.name
        is_user_started = is_started_by_user(PLUGIN / file)
        name = f"/kulmine:{name}" if is_user_started else name
        tools_by_moment = {"UserPromptSubmit" if is_user_started else "Tool": []}
        files = skill_files(PLUGIN / file) + words.get("files", [])
    elif file.startswith("agents/"):
        kind, name, tools_by_moment = "subagent", f"kulmine:{Path(file).stem}", {"Tool": []}
    elif file.startswith("rules/"):
        kind, tools_by_moment = "guide", {"SessionStart": [], "SubagentStart": []}
    elif file.endswith(".md"):
        kind = "guide"
    elif file.endswith(".tsx"):
        kind = "module"
    else:
        kind = "hook" if file in tools_by_moment_by_file else "program"
    return {"file": file, "name": name or Path(file).name, "kind": kind, "has_model": words.get("has_model", False),
            "says": words["says"], "files": files, "is_off": settings.is_file_off(file, root),
            "moments": [{"moment": moment, "tools": tools, "says": words.get("at", {}).get(moment, words["says"])}
                        for moment, tools in tools_by_moment.items()]}


def described_part(words: dict, tools_by_moment_by_file: dict[str, dict[str, list[str]]], root: Path) -> dict:
    """One part of a layer. A part with a setting takes its name and its summary from it, and shows the project's choice."""
    pieces = [described_piece(piece, tools_by_moment_by_file, root) for piece in words["pieces"]]
    if "setting" not in words:
        return {"name": words["name"], "summary": words["summary"], "is_off": False, "choice": None, "pieces": pieces}
    setting = settings.SETTING_BY_KEY[words["setting"]]
    option = settings.chosen(setting.key, root)
    return {"name": setting.label, "summary": setting.description, "is_off": option == settings.OFF,
            "choice": {**setting.options, settings.OFF: "Off"}[option], "pieces": pieces}


def snapshot(root: Path) -> dict:
    """The whole map, as the project around `root` has it: its layers, the files under every layer, the moments of a
    session, the ways back from one moment to an earlier one, and the story of one turn."""
    words = json.loads(WORDS.read_text(encoding="utf-8"))
    tools_by_moment_by_file = hook_moments()
    events = {event for tools_by_moment in tools_by_moment_by_file.values() for event in tools_by_moment}
    moment_ids = [moment["id"] for moment in words["moments"]]
    layers = [{"name": layer["name"], "summary": layer["summary"],
               "parts": [described_part(part, tools_by_moment_by_file, root) for part in layer["parts"]]}
              for layer in words["layers"]]
    base = {**words["base"], "pieces": [described_piece(piece, tools_by_moment_by_file, root)
                                        for piece in words["base"]["pieces"]]}
    for part in (*(part for layer in layers for part in layer["parts"]), base):
        for piece in part["pieces"]:
            piece["moments"].sort(key=lambda acting: moment_ids.index(acting["moment"]))
    return {"layers": layers, "base": base,
            "moments": [{**moment, "event": moment["id"] if moment["id"] in events else None} for moment in words["moments"]],
            "returns": words["returns"], "story": words["story"]}
