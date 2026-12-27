"""The map of kulmine for the web app's Architecture screen: its layers, the parts of each layer, the files behind each
part and the moments of a Claude Code session in which each file acts. The harness files of the open project, which the user
manages from the map, stand on it too, each once: in a layer of their own, or, when the project is kulmine itself, behind
the part of kulmine they belong to.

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
for scripts in (PLUGIN / "hooks", PLUGIN / "hooks" / "stop", PLUGIN / "hooks" / "instructions",
                PLUGIN / "skills" / "context-review" / "scripts"):
    sys.path.insert(0, str(scripts))
import approvals  # noqa: E402
import end_turn  # noqa: E402
import harness_files  # noqa: E402
import settings  # noqa: E402

WORDS = HERE / "architecture.json"
MANIFEST = Path(".claude-plugin") / "plugin.json"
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


def frontmatter_value(file: Path, key: str) -> str:
    """The value of `key` in the file's frontmatter on one line, the entries of a list with a comma between them; "" without
    one."""
    frontmatter = FRONTMATTER.match(file.read_text(encoding="utf-8", errors="replace"))
    found = frontmatter and re.search(rf"^{key}:[ \t]*(.*(?:\n(?:[ \t]+|- ).*)*)", frontmatter[1], re.M)
    if not found:
        return ""
    # `splitlines` gives no line for a key without a value.
    first, *others = found[1].split("\n")
    if any(line.lstrip().startswith("- ") for line in others):
        entries = [line.strip().removeprefix("- ") for line in others]
    elif first.startswith("["):
        entries = first.strip("[] ").split(",")
    else:
        return " ".join(line.strip() for line in ("" if first.strip() in ("|", ">", "|-", ">-") else first, *others)).strip(" \"'")
    return ", ".join(entry.strip(" \"'") for entry in entries)


def is_started_by_user(skill: Path) -> bool:
    """Whether only the user starts the skill, with its slash command."""
    return frontmatter_value(skill, "disable-model-invocation") == "true"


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


def described_pieces(words: list[dict], tools_by_moment_by_file: dict[str, dict[str, list[str]]], root: Path) -> list[dict]:
    """The files of a part, without the ones that are gone: in a checkout of kulmine the user may delete a file from the map."""
    return [described_piece(piece, tools_by_moment_by_file, root) for piece in words if (PLUGIN / piece["file"]).is_file()]


def described_part(words: dict, tools_by_moment_by_file: dict[str, dict[str, list[str]]], root: Path) -> dict:
    """One part of a layer. A part with a setting takes its name and its summary from it, and shows the project's choice."""
    pieces = described_pieces(words["pieces"], tools_by_moment_by_file, root)
    if "setting" not in words:
        return {"name": words["name"], "summary": words["summary"], "is_off": False, "choice": None, "pieces": pieces}
    setting = settings.SETTING_BY_KEY[words["setting"]]
    option = settings.chosen(setting.key, root)
    return {"name": setting.label, "summary": setting.description, "is_off": option == settings.OFF,
            "choice": {**setting.options, settings.OFF: "Off"}[option], "pieces": pieces}


# ---------------------------------------------------------------------------------------------------------------------
# The harness files of the open project.

def is_kulmine(root: Path) -> bool:
    """Whether the project is kulmine itself, in any checkout of it."""
    try:
        names = [json.loads((folder / MANIFEST).read_text(encoding="utf-8")).get("name") for folder in (root, PLUGIN)]
    except (OSError, ValueError, AttributeError):
        return False
    return names[0] == names[1]


def folder_of(path: str) -> str:
    """The folder of the project a harness file is about, "" for the whole project: the one that holds the file, or the
    `.claude` or `skills` folder around it."""
    folders = Path(path).parts[:-1]
    for name in (".claude", "skills"):
        if name in folders:
            return "/".join(folders[:folders.index(name)])
    return "/".join(folders) if Path(path).name in harness_files.MECHANISM_BY_NAME else ""


def skill_folder(path: str) -> Path:
    """The folder of the skill a file belongs to."""
    parents = Path(path).parents
    return next((parent for parent in parents if parent.parent.name == "skills"), parents[0])


def way_to_load(path: str, mechanism: str, root: Path) -> str:
    """The way Claude Code loads a harness file, a key of `loads` in `architecture.json`
    (https://code.claude.com/docs/en/memory, .../skills, .../sub-agents and .../output-styles)."""
    file, folder = root / path, folder_of(path)
    if mechanism == "instructions":
        rivals = [root / folder / name for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")]
        readers = [rival for rival in rivals if rival.is_file() and rival.resolve() != file.resolve()]
        if file.name == "AGENTS.md" and readers:
            is_imported = any(re.search(r"@(\./|\.\./)?AGENTS\.md\b", rival.read_text(encoding="utf-8", errors="replace")) for rival in readers)
            return ("folder" if folder else "imported") if is_imported else "skipped"
        return "folder" if folder else "always"
    if mechanism == "rule":
        if ".claude" not in Path(path).parts:
            return "unloaded"
        return "paths" if frontmatter_value(file, "paths") else "folder" if folder else "always"
    if mechanism == "skill":
        return "typed" if file.name == "SKILL.md" and is_started_by_user(file) else "skill"
    if mechanism == "command":
        return "typed" if is_started_by_user(file) else "command"
    return {"subagent": "subagent", "output style": "style", "hook rules": "unloaded"}[mechanism]


def project_piece(files: list[str], mechanism: str, root: Path, loads: dict) -> dict:
    """One harness file of the project, or the files of one of its skills, its instructions first."""
    file = files[0]
    path, folder = Path(file), folder_of(file)
    name = {"instructions": folder or "Whole project", "skill": skill_folder(file).name, "command": f"/{path.stem}",
            "hook rules": path.parent.name}.get(mechanism, path.stem)
    load = loads[way_to_load(file, mechanism, root)]
    says = load["says"].format(folder=folder, name=name.lstrip("/"), paths=frontmatter_value(root / file, "paths"))
    description = re.split(r"(?<=[.!?])\s", frontmatter_value(root / file, "description"))[0]
    kind = {"skill": "skill", "command": "skill", "subagent": "subagent"}.get(mechanism, "guide")
    return {"file": file, "name": name, "kind": kind, "has_model": False, "says": description or says, "files": files,
            "managed": files, "is_off": False, "moments": [{"moment": moment, "tools": [], "says": says} for moment in load["at"]]}


def project_layer(paths: list[str], words: dict, root: Path) -> dict | None:
    """The layer of the project's harness files at `paths`: one part for each mechanism that brings some to the agent. None
    without any."""
    parts = []
    for part in words["parts"]:
        files_by_piece: dict[str, list[str]] = {}
        for path in paths:
            if harness_files.mechanism(path) == part["mechanism"]:
                files_by_piece.setdefault(str(skill_folder(path)) if part["mechanism"] == "skill" else path, []).append(path)
        pieces = [project_piece(sorted(files, key=lambda file: (Path(file).name != "SKILL.md", file)), part["mechanism"], root, words["loads"])
                  for files in files_by_piece.values()]
        # The files about the whole project come before those about one folder, and CLAUDE.md before the file it may import.
        pieces.sort(key=lambda piece: (bool(folder_of(piece["file"])), Path(piece["file"]).name == "AGENTS.md"))
        if pieces:
            parts.append({"name": part["name"], "summary": part["summary"], "is_off": False, "choice": None, "pieces": pieces})
    return {"name": words["name"], "summary": words["summary"], "is_project": True, "parts": parts} if parts else None


def snapshot(root: Path) -> dict:
    """The whole map, as the project around `root` has it: its layers, the files under every layer, the moments of a
    session, the ways back from one moment to an earlier one, and the story of one turn. In each piece `managed` names the
    project's harness files behind it."""
    words = json.loads(WORDS.read_text(encoding="utf-8"))
    tools_by_moment_by_file = hook_moments()
    events = {event for tools_by_moment in tools_by_moment_by_file.values() for event in tools_by_moment}
    moment_ids = [moment["id"] for moment in words["moments"]]
    layers = [{"name": layer["name"], "summary": layer["summary"], "is_project": False,
               "parts": [described_part(part, tools_by_moment_by_file, root) for part in layer["parts"]]}
              for layer in words["layers"]]
    base = {**words["base"], "pieces": described_pieces(words["base"]["pieces"], tools_by_moment_by_file, root)}
    paths = approvals.context_files(root, is_harness=True)
    is_own_map = is_kulmine(root)
    for part in (*(part for layer in layers for part in layer["parts"]), base):
        for piece in part["pieces"]:
            piece["moments"].sort(key=lambda acting: moment_ids.index(acting["moment"]))
            piece["managed"] = [file for file in piece["files"] if is_own_map and file in paths]
            paths = [path for path in paths if path not in piece["managed"]]
    if (own_layer := project_layer(paths, words["project"], root)) is not None:
        layers.insert(0, own_layer)
    return {"layers": layers, "base": base,
            "moments": [{**moment, "event": moment["id"] if moment["id"] in events else None} for moment in words["moments"]],
            "returns": words["returns"], "story": words["story"]}
