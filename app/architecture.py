"""The map of kulmine for the web app's Architecture screen: its layers, the parts of each layer, the files behind each
part and the moments of a Claude Code session in which each file acts. The harness files of the open project, which the user
manages from the map, stand on it too, each once: in a layer of their own, or, when the project is kulmine itself, behind
the part of kulmine they belong to.

`architecture.json` holds the words. Code computes the rest, so the map can't drift from the plugin: the moments and the
tools of a hook come from `hooks/hooks.json`, the files of a skill from its
folder, the person or agent that starts a skill from its frontmatter, the state of each switch from `hooks/switches.py`, and the rules with an id from `rules/`, `skills/` and `agents/` (`hooks/hook_rules.py`), each with the hooks
that check it (`rule_checks`).
`test_architecture.py` fails when the map misses a file that acts on the agent, or a rule of the plugin.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
for scripts in (PLUGIN / "hooks", PLUGIN / "hooks" / "instructions",
                PLUGIN / "skills" / "self-improvement" / "instructing-agents" / "scripts"):
    sys.path.insert(0, str(scripts))
import approvals  # noqa: E402
import harness_files  # noqa: E402
import hook_rules  # noqa: E402
import settings  # noqa: E402
import switches  # noqa: E402

WORDS = HERE / "architecture.json"
MANIFEST = Path(".claude-plugin") / "plugin.json"
HOOK_SCRIPT = re.compile(r'run_hook\.py" "([^"]+)"')
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---", re.S)
# A matcher for one tool, whichever server gives it.
ONE_TOOL = re.compile(r"\^mcp__\.\*__(\w+)\$")
# The events the map shows as one moment: Claude Code fires `PostToolUseFailure` after a failed command and `PostToolUse` after the
# others, and `UserPromptExpansion` for a message that is a command.
MOMENT_BY_EVENT = {"PostToolUseFailure": "PostToolUse", "UserPromptExpansion": "UserPromptSubmit"}


def tool_names(matcher: str) -> list[str]:
    """The names in a hook's matcher, for a person to read: a pattern over the tools of Linear's server is "Linear", and one over
    the tools that write a scheduled task "scheduled tasks"."""
    if "mcp__scheduled-tasks__" in matcher:
        return ["scheduled tasks"]
    one_tool = ONE_TOOL.fullmatch(matcher)
    if "mcp__" in matcher and not one_tool:
        return ["Linear"]
    return [one_tool[1]] if one_tool else [name for name in matcher.strip("^$").split("|") if name]


def hook_moments() -> dict[str, dict[str, list[str]]]:
    """Each hook script, by its path in the plugin, with the moments it runs in and the tools it waits for in each."""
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


# ---------------------------------------------------------------------------------------------------------------------
# The pieces, the parts and their switches.

def switch_state(key: str, project_switches: switches.Switches) -> dict:
    """A switch for the screen: its state, and the reason of a state the project's own choice doesn't give. `is_on` of a group is its
    own state, whatever the pieces inside chose for themselves."""
    switch = switches.tree()[key]
    return {"key": key, "is_on": project_switches.is_on(key), "is_protection": project_switches.is_protected(switch),
            "off_with": project_switches.cause_of(key), "variable": project_switches.variable_of(key),
            "followers": switches.Switches({}).followers_outside(key)}


def effect_of(kind: str, file: str, tools_by_moment: dict[str, list[str]]) -> str:
    """The time from which a change of the piece's switch counts, an id of `effects` in `architecture.json`. A guide follows your
    messages, because `hooks/guides/inject_guides.py` tells an open session. A hook follows its latest moment."""
    if file.startswith("rules/"):
        return "message"
    if kind != "hook":
        return "interface" if kind == "module" else "use"
    return "start" if "SessionStart" in tools_by_moment else "message" if "UserPromptSubmit" in tools_by_moment else "call"


def described_piece(words: dict, off_words: dict, tools_by_moment_by_file: dict[str, dict[str, list[str]]],
                    project_switches: switches.Switches) -> dict:
    """One file of a part, with its kind, its name, the files that go with it, the moments it acts in, in the order of the hooks
    (`snapshot` puts them in that of the session), and its state."""
    file, name, files = words["file"], words.get("name"), [words["file"], *words.get("files", [])]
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
        kind, tools_by_moment = "guide", tools_by_moment or {"SessionStart": [], "SubagentStart": []}
    elif file.endswith(".md"):
        kind = "guide"
    elif file.endswith(".tsx"):
        kind = "module"
    else:
        kind = "hook"
    is_skill_file = kind == "guide" and not file.startswith("rules/")
    return {"file": file, "name": name or Path(file).name, "kind": kind,
            "says": words["says"], "files": files, "is_off": not project_switches.is_on(file),
            "switch": None if "always_on" in words else switch_state(file, project_switches), "always_on": words.get("always_on", ""),
            "off_says": words.get("off") or off_words["file" if is_skill_file else kind],
            "effect": words.get("effect") or effect_of(kind, file, tools_by_moment),
            "moments": [{"moment": moment, "tools": tools, "says": words.get("at", {}).get(moment, words["says"])}
                        for moment, tools in tools_by_moment.items()]}


def described_setting(key: str, root: Path) -> dict:
    """The options of a part with more to choose than on and off, and the project's choice."""
    setting = settings.SETTING_BY_KEY[key]
    return {"key": key, "option": settings.chosen(key, root),
            "options": [{"option": name, **option._asdict()} for name, option in setting.options.items()]}


def described_part(words: dict, off_words: dict, tools_by_moment_by_file: dict[str, dict[str, list[str]]],
                   checks_by_rule: dict[str, list[dict]], project_switches: switches.Switches, root: Path) -> dict:
    """One part of a layer, without the files that are gone: in a checkout of kulmine the user may delete a file from the map. The
    one piece of a part takes the switch of the part, so the screen has one switch for the two."""
    pieces = [described_piece(piece, off_words, tools_by_moment_by_file, project_switches) for piece in words["pieces"]
              if (PLUGIN / piece["file"]).is_file()]
    if len(words["pieces"]) == 1 and pieces and pieces[0]["switch"]:
        pieces[0]["switch"] = {**pieces[0]["switch"], "key": words["key"]}
    rules = [rule for piece in words["pieces"] for source in piece.get("rules", [])
             for rule in described_rules(source, piece["file"], checks_by_rule, project_switches)]
    # Two hooks may share a rules file, whose order the reader finds in the list too.
    rules.sort(key=lambda rule: (rule["path"], hook_rules.ids_in(rule["path"]).index(rule["id"])))
    return {"name": words["name"], "summary": words["summary"], "switch": switch_state(words["key"], project_switches),
            "setting": described_setting(words["setting"], root) if "setting" in words else None, "pieces": pieces, "rules": rules}


# ---------------------------------------------------------------------------------------------------------------------
# The rules of the hooks.

def rule_checks(layers: list[dict], project_switches: switches.Switches) -> dict[str, list[dict]]:
    """The checks of each rule, by its id: the hooks whose code cites the id in its feedback. `is_off` tells a check the
    project disabled."""
    checks_by_rule: dict[str, list[dict]] = {}
    for hook in (piece for layer in layers for part in layer["parts"] for piece in part["pieces"]):
        scripts = [file for file in (hook["file"], *hook.get("files", [])) if file.startswith("hooks/") and file.endswith(".py")]
        for rule_id in sorted({rule_id for script in scripts for rule_id in hook_rules.cited_ids(PLUGIN / script)}):
            checks_by_rule.setdefault(rule_id, []).append({"file": hook["file"], "is_off": not project_switches.is_on(hook["file"])})
    return checks_by_rule


def described_rules(source: str, hook: str, checks_by_rule: dict[str, list[dict]], project_switches: switches.Switches) -> list[dict]:
    """The rules in `source` (`hooks/hook_rules.py`), each with its place in the file and its checks. The script `hook` tells
    a rule to the agent. A rule is off once the project disabled each of its checks."""
    path, rule_ids = source.partition("#")[0], set(hook_rules.ids_in(source))
    source_rules = []
    for section in approvals.sections((PLUGIN / path).read_text(encoding="utf-8")):
        for rule in hook_rules.RULE.finditer(section.text):
            if rule["id"] not in rule_ids:
                continue
            checks = checks_by_rule.get(rule["id"], [])
            is_off = all(check["is_off"] for check in checks) if checks else not project_switches.is_on(hook)
            source_rules.append({"id": rule["id"], "text": hook_rules.rule_text(rule), "path": path, "section": section.key,
                                 "heading": section.heading, "checks": checks, "told_by": hook, "is_off": is_off})
    return source_rules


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
    return {"subagent": "subagent", "output style": "style"}[mechanism]


def project_piece(files: list[str], mechanism: str, root: Path, loads: dict) -> dict:
    """One harness file of the project, or the files of one of its skills, its instructions first."""
    file = files[0]
    path, folder = Path(file), folder_of(file)
    name = {"instructions": folder or "Whole project", "skill": skill_folder(file).name, "command": f"/{path.stem}"}.get(
        mechanism, path.stem)
    load = loads[way_to_load(file, mechanism, root)]
    says = load["says"].format(folder=folder, name=name.lstrip("/"), paths=frontmatter_value(root / file, "paths"))
    description = re.split(r"(?<=[.!?])\s", frontmatter_value(root / file, "description"))[0]
    kind = {"skill": "skill", "command": "skill", "subagent": "subagent"}.get(mechanism, "guide")
    return {"file": file, "name": name, "kind": kind, "says": description or says, "files": files,
            "managed": files, "is_off": False, "switch": None, "always_on": "", "moments": [{"moment": moment, "tools": [], "says": says} for moment in load["at"]]}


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
            parts.append({"name": part["name"], "summary": part["summary"], "switch": None, "setting": None, "pieces": pieces, "rules": []})
    return {"name": words["name"], "summary": words["summary"], "is_project": True, "switch": None, "parts": parts} if parts else None


def snapshot(root: Path) -> dict:
    """The whole map, as the project around `root` has it: its layers and the switch for all of kulmine, the moments of a session, the
    ways back from one moment to an earlier one, and the story of one turn. In each piece `managed` names the project's harness files
    behind it."""
    words = json.loads(WORDS.read_text(encoding="utf-8"))
    tools_by_moment_by_file = hook_moments()
    events = {event for tools_by_moment in tools_by_moment_by_file.values() for event in tools_by_moment}
    moment_ids = [moment["id"] for moment in words["moments"]]
    project_switches = switches.of_project(root)
    checks_by_rule = rule_checks(words["layers"], project_switches)
    layers = [{"name": layer["name"], "summary": layer["summary"], "is_project": False, "switch": switch_state(layer["key"], project_switches),
               "parts": [described_part(part, words["off"], tools_by_moment_by_file, checks_by_rule, project_switches, root) for part in layer["parts"]]}
              for layer in words["layers"]]
    paths = approvals.context_files(root, is_harness=True)
    is_own_map = is_kulmine(root)
    for piece in (piece for layer in layers for part in layer["parts"] for piece in part["pieces"]):
        piece["moments"].sort(key=lambda acting: moment_ids.index(acting["moment"]))
        piece["managed"] = [file for file in piece["files"] if is_own_map and file in paths]
        paths = [path for path in paths if path not in piece["managed"]]
    if (own_layer := project_layer(paths, words["project"], root)) is not None:
        layers.insert(0, own_layer)
    after_enabling_all = project_switches.enabled(switches.ALL)
    return {"layers": layers, "switch": switch_state(switches.ALL, project_switches), "effects": words["effects"],
            "stays_off": [piece.key for piece in after_enabling_all.pieces(switches.ALL) if not after_enabling_all.is_on(piece.key)],
            "moments": [{**moment, "event": moment["id"] if moment["id"] in events else None} for moment in words["moments"]],
            "returns": words["returns"], "story": words["story"]}
