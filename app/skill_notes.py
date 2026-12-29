"""Move the skill notes of the agent's branch of the knowledge base (KB) from the old folder and form to today's.

A skill note teaches an agent to carry out one kind of task. It was a note `meta-task/create website.md`, and it is a skill in
the open Agent Skills format, `skills/create-website/SKILL.md` (https://agentskills.io/specification). `move_old_notes`
(`kulmine kb ai skills`) makes one commit: the notes in their new place and form, and every link to them pointing there.
The text below the frontmatter stays as it is, apart from the links. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
from pathlib import Path

import ai_copy
import kb as kb_module
import kb_merge
import kb_version
import note_text

SUBJECT = f"Skill notes: move {kb_module.OLD_SKILLS}/ to {kb_module.SKILLS}/, in the Agent Skills format"
# A link that shows no name of its own would show `SKILL`. The code of a note stays as written.
BARE_LINK = re.compile(rf"(?P<code>{note_text.CODE.pattern})"
                       rf"|(?<!!)\[\[(?P<target>{kb_module.SKILLS}/[^\]|#^\\\n/]+/SKILL)(?P<heading>[#^][^\]|\\\n]*)?\]\]",
                       note_text.CODE.flags)


def new_paths(version: kb_version.Version) -> dict[str, str]:
    """The path of each old skill note as a skill. Two notes with the same name take the one of their folder too."""
    old_notes = [path for path in version.notes if kb_module.is_skill_note(path) and not kb_module.is_skill_file(path)]
    taken_names = {Path(path).parts[1] for path in version.files if path.startswith(f"{kb_module.SKILLS}/")}
    new_path_by_old = {}
    for path in old_notes:
        folder_names = Path(path).parts[1:-1]
        candidates = [note_text.skill_name(name) for name in (Path(path).stem, " ".join([*folder_names, Path(path).stem]))]
        name = next((name for name in candidates if name and name not in taken_names), "")
        if name:
            taken_names.add(name)
            new_path_by_old[path] = f"{kb_module.SKILLS}/{name}/{kb_module.SKILL_FILE}"
    return new_path_by_old


def with_shown_names(text: str, name_by_link: dict[str, str]) -> str:
    """The text with the old name of each moved note in the links that show none. In a table the bar takes a backslash."""
    def named(link: re.Match) -> str:
        if link["code"] or link["target"] not in name_by_link:
            return link[0]
        is_in_table = text[text.rfind("\n", 0, link.start()) + 1:].lstrip(" \t").startswith("|")
        return f"[[{link['target']}{link['heading'] or ''}{chr(92) if is_in_table else ''}|{name_by_link[link['target']]}]]"

    return BARE_LINK.sub(named, text)


def move_old_notes(kb: Path) -> dict:
    """Move the old skill notes of the agent's branch, in one commit. Returns the commit (`""` when nothing moved), the
    `skill_notes` with their old path and summary, whose descriptions the agent has still to write, the old notes `left`
    for want of a free name, and the notes that still `mention` the old folder in their text."""
    copy = Path(ai_copy.open_copy(kb)["copy"])
    agent = ai_copy.committed_version(kb, ai_copy.AI_BRANCH)
    new_path_by_old = new_paths(agent)
    left = [path for path in agent.notes if path.startswith(f"{kb_module.OLD_SKILLS}/") and path not in new_path_by_old]
    if not new_path_by_old:
        return {"commit": "", "skill_notes": [], "left": left, "mention": []}
    path_by_path = {path: new_path_by_old.get(path, path) for path in agent.files}
    next_version = kb_merge.Merged()
    next_version.files = {path_by_path[path]: file for path, file in agent.files.items()}
    translation = kb_version.Translation(agent, kb_version.Version(next_version.files, lambda _: {}), path_by_path)
    name_by_link = {kb_version.link_name(new_path): Path(path).stem for path, new_path in new_path_by_old.items()}
    mention = []
    for path in agent.notes:
        old_text, new_path = agent.text(path), path_by_path[path]
        text = with_shown_names(translation.of(old_text, path, new_path), name_by_link)
        if path in new_path_by_old:
            text = note_text.as_skill(new_path, text, Path(path).stem)
        if text != old_text:
            next_version.text_by_path[new_path] = text
        if f"{kb_module.OLD_SKILLS}/" in text:
            mention.append(new_path)
    commit = ai_copy.git(kb, "commit-tree", ai_copy.write_tree(kb, next_version), "-p", ai_copy.AI_BRANCH, "-m", SUBJECT).strip()
    ai_copy.git(copy, "merge", "-q", "--ff-only", commit)
    return {"commit": commit, "left": left, "mention": mention,
            "skill_notes": [{"path": new_path, "was": path, "old_summary": kb_module.frontmatter(agent.text(path)).get("summary", "")}
                            for path, new_path in new_path_by_old.items()]}
