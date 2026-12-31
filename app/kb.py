#!/usr/bin/env python3
"""Connect the user's KB to kulmine and read its notes.

`kb.py` prints the connected KB, the folders kulmine skips and the number of notes as JSON; `kb.py connect
[PATH]` connects the KB at PATH, or asks which of the folders Obsidian has opened to connect; `kb.py notes [FOLDER]`
prints the path of every note, one per line; `kb.py search QUERY` the notes that best match QUERY, the ones the agent
reads; `kb.py log` the notes saved last from kulmine's pages; `kb.py lint [FOLDER]` what the links between the
notes show; `kb.py exclude FOLDER...` and `kb.py include FOLDER...` change the folders kulmine skips;
`kb.py lint-skip FOLDER...` and `kb.py lint-include FOLDER...` the folders the lint skips; `kb.py ids` gives every note
an id; `kb.py ai` the agent's own branch.

The KB is the user's, not a project's: its path is kept in `$KULMINE_CONFIG_HOME/config.json`, by default
`${XDG_CONFIG_HOME:-~/.config}/kulmine/config.json`. kulmine reads every note of the KB outside the hidden folders
and outside the folders listed in `.kulmine/excluded.json` inside the KB, `{"folders": ["Health", "Journal"]}`: the
user keeps there what no session should read, like health records or a diary. Standard library only, Python 3.9 or
later.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import functools
import json
import math
import os
import re
import shlex
import sys
import unicodedata
import urllib.parse
from pathlib import Path

# The commands import the other modules of the app where they need them, since those import this one.
sys.path.insert(0, str(Path(__file__).resolve().parent))

CONFIG = Path(os.environ.get("KULMINE_CONFIG_HOME")
              or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kulmine") / "config.json"
EXCLUDED = Path(".kulmine") / "excluded.json"
# The folders the lint skips, the archive of closed courses or projects: search still reads them.
LINT_SKIPPED = Path(".kulmine") / "lint-skipped.json"
EVAL = Path(".kulmine") / "search-eval.json"
# The folder of the KB skills, at the top of the KB. Each one is a skill in the open Agent Skills format
# (agentskills.io/specification): a folder with the skill's name, and in it the note `SKILL.md`.
SKILLS = "skills"
SKILL_FILE = "SKILL.md"
# The folder and the form of the KB skills before they took that format, `meta-task/<name>.md`: kulmine reads a KB that
# still has them, and `kulmine kb ai skills` (`kb_skills.py`) moves them.
OLD_SKILLS = "meta-task"
SKILL_STAYS = f"The agent finds a KB skill only in {SKILLS}, so {{name}} stays there."
# Obsidian's own list of the folders it has opened, on macOS, Linux and Windows.
OBSIDIAN_CONFIGS = [Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json",
                    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "obsidian" / "obsidian.json",
                    Path(os.environ.get("APPDATA") or Path.home()) / "obsidian" / "obsidian.json"]


class Invalid(Exception):
    pass


class Changed(Invalid):
    pass


# The keys of a configuration written before the KB had its name, each with the key it has today.
KEY_BY_OLD_KEY = {"vault": "kb"}


def read_config() -> dict:
    """The user's configuration, with the old keys under today's names."""
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        return {**{KEY_BY_OLD_KEY[key]: setting for key, setting in config.items() if key in KEY_BY_OLD_KEY},
                **{key: setting for key, setting in config.items() if key not in KEY_BY_OLD_KEY}}
    except (OSError, ValueError, AttributeError):
        return {}


def save_config(config: dict) -> None:
    """Write the user's configuration. A file with a syntax error stays: `read_config` finds nothing in it, so a write would
    erase every choice the user made."""
    try:
        json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    except ValueError as error:
        raise Invalid(f"{CONFIG} is not valid JSON, so nothing was saved: {error}") from error
    config_path = CONFIG.resolve()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    # The file changes in one step: a hook or the web app may read it at any moment.
    unfinished_config_path = config_path.with_name(f"{config_path.name}.{os.getpid()}.new")
    unfinished_config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    unfinished_config_path.replace(config_path)


def connected() -> Path | None:
    kb_path = read_config().get("kb")
    return Path(kb_path) if kb_path and Path(kb_path).is_dir() else None


def obsidian_folders() -> list[str]:
    """The folders Obsidian has opened on this computer, the most recently opened first."""
    for obsidian_config in OBSIDIAN_CONFIGS:
        try:
            known_folders = json.loads(obsidian_config.read_text(encoding="utf-8"))["vaults"].values()
        except (OSError, ValueError, KeyError, AttributeError):
            continue
        found = sorted(known_folders, key=lambda known: -(known.get("ts") or 0))
        return [known["path"] for known in found if Path(known.get("path") or "").is_dir()]
    return []


def connect(path: str) -> Path:
    kb = Path(path).expanduser().resolve()
    if not kb.is_dir():
        raise Invalid(f"No folder at {kb}. Check the path.")
    (kb / EXCLUDED).parent.mkdir(parents=True, exist_ok=True)
    config, earlier_kb = read_config(), connected()
    config["kb"] = str(kb)
    save_config(config)
    if earlier_kb and earlier_kb != kb:
        import records  # noqa: PLC0415

        records.carry(earlier_kb, kb)
    return kb


def is_hidden(relative: Path) -> bool:
    return any(part.startswith(".") for part in relative.parts)


def folders(kb: Path) -> list[str]:
    """Every folder of the KB outside the hidden ones (`.obsidian`, `.kulmine`, `.trash`), the ones kulmine skips
    included: the KB screen offers them to exclude."""
    found = []
    for parent, children, _ in os.walk(kb):
        children[:] = sorted(child for child in children if not child.startswith("."))
        found.extend(str((Path(parent) / child).relative_to(kb)) for child in children)
    return sorted(found)


def excluded(kb: Path, listing: Path = EXCLUDED) -> list[str]:
    """The folders kulmine skips (or, with `listing` set to `LINT_SKIPPED`, the lint skips), the ones missing from the
    disk included: a cloud session's clone never has them, and a folder that comes back stays private."""
    try:
        listed = [own_spelling(kb, str(folder)) for folder in
                  json.loads((kb / listing).read_text(encoding="utf-8")).get("folders") or []]
    except (OSError, ValueError, AttributeError):
        return []
    return sorted({str(folder).strip("/") for folder in listed} - {""})


def save_excluded(kb: Path, excluded_folders: list[str], listing: Path = EXCLUDED) -> None:
    import ai_copy  # noqa: PLC0415

    if ai_copy.is_notes_only(kb):
        raise Invalid("A cloud session only reads the KB's settings. Change them on your computer and push the KB.")
    # A folder already listed can be missing from the disk: only the new ones have to exist.
    for folder in set(excluded_folders) - set(excluded(kb, listing)):
        target = (kb / folder).resolve()
        if (not folder or not (target.is_dir() or target.suffix == ".md" and target.is_file())
                or not target.is_relative_to(kb.resolve()) or is_hidden(Path(folder))):
            raise Invalid(f"{folder} is not a folder or a note of the KB.")
    (kb / listing).parent.mkdir(parents=True, exist_ok=True)
    (kb / listing).write_text(json.dumps({"folders": sorted(set(excluded_folders))}, indent=2, ensure_ascii=False)
                                  + "\n", encoding="utf-8")


def readable_folders(kb: Path) -> list[str]:
    """The folders a note can go into: every folder outside the hidden ones and the ones kulmine skips."""
    skipped = excluded(kb)
    return [f for f in folders(kb) if not any(f == x or f.startswith(x + "/") for x in skipped)]


# The search reads the pages the user keeps in the KB too.
SEARCHED_SUFFIXES = (".md", ".html")


def notes(kb: Path, folder: str = "", suffixes: tuple[str, ...] = (".md",)) -> list[str]:
    """Every note of the KB, or of `folder`, outside the hidden folders and the folders kulmine skips."""
    skipped = {Path(f).parts for f in excluded(kb)}
    if any(Path(folder).parts[:len(parts)] == parts for parts in skipped):
        return []
    found = []
    for parent, children, files in os.walk(kb / folder):
        relative = Path(parent).relative_to(kb)
        children[:] = sorted(child for child in children
                             if not child.startswith(".") and (relative / child).parts not in skipped)
        found.extend(str(relative / file) for file in files
                     if file.endswith(suffixes) and (relative / file).parts not in skipped)
    return sorted(found)


def screen_address(note: str) -> str:
    """The address of the note on the KB screen."""
    return f"/kb#{urllib.parse.quote(note)}"


UNSAFE_IN_NAMES = re.compile(r'[\\/:*?"<>|#^\[\]]')


def safe_name(name: str) -> str:
    """`name` as a file's name: without the characters Obsidian refuses or the leading dot of a hidden file."""
    return " ".join(UNSAFE_IN_NAMES.sub(" ", name).split()).lstrip(".")


def comparable(text: str) -> str:
    """`text` normalized for comparison, casefolded and in Unicode's normalization form C (NFC): like Obsidian, kulmine
    ignores the case of a name and the encoding of its accents."""
    return unicodedata.normalize("NFC", text).casefold()


def own_spelling(kb: Path, path: str) -> str:
    """`path` spelled as on the disk, so that a user who types `diary` reaches `Diary`; a name the disk lacks stays as
    typed."""
    spelled_names: list[str] = []
    for typed_name in path.strip("/").split("/"):
        try:
            names = os.listdir(kb.joinpath(*spelled_names))
        except OSError:
            names = []
        namesakes = [name for name in names if comparable(name) == comparable(typed_name)]
        spelled_names.append(typed_name if typed_name in namesakes or not namesakes else namesakes[0])
    return "/".join(spelled_names)


def is_other_case_on_disk(kb: Path, path: str) -> bool:
    """Whether the disk holds `path` only under a name in another case, such as `Tools.md` for `tools.md`."""
    return unicodedata.normalize("NFC", own_spelling(kb, path)) != unicodedata.normalize("NFC", path)


def note_index(kb: Path, every_folder: bool = False) -> dict[str, list[str]]:
    """The notes kulmine reads, by their `comparable` name without `.md`; with `every_folder`, also those in the folders
    it skips, as Obsidian sees them to resolve a link."""
    notes_by_name: dict[str, list[str]] = {}
    skipped = set() if every_folder else {Path(f).parts for f in excluded(kb)}
    for parent, children, files in os.walk(kb):
        relative = Path(parent).relative_to(kb)
        children[:] = [child for child in children
                       if not child.startswith(".") and (relative / child).parts not in skipped]
        for file in files:
            if file.endswith(".md") and (relative / file).parts not in skipped:
                notes_by_name.setdefault(comparable(file[:-3]), []).append(str(relative / file))
    return notes_by_name


def folders_and_name(note: str) -> list[str]:
    """The note's folders and its name without the extension. Python 3.13 raises an error on `with_suffix("")` for a
    note named `..md`, so the folders and the name split here."""
    note_path = Path(note)
    return [*note_path.parent.parts, note_path.stem]


def is_skill_file(note: str) -> bool:
    """Whether the path is the one of a skill in the KB, `skills/create-website/SKILL.md`."""
    parts = Path(note).parts
    return len(parts) == 3 and parts[0] == SKILLS and parts[2] == SKILL_FILE


def is_kb_skill(note: str) -> bool:
    """Whether the note at this path in the KB teaches an agent to carry out one kind of task, in today's form or the old one."""
    return is_skill_file(note) or note.startswith(f"{OLD_SKILLS}/") and note.endswith(".md")


def note_name(note: str) -> str:
    """The note's name in words: its file's name, or the skill's name for a skill, `create-website` as "create website"."""
    return Path(note).parts[1].replace("-", " ") if is_skill_file(note) else folders_and_name(note)[-1]


def shown_path(note: str) -> str:
    """The path that names the note to the user: a skill's folder and file are one note, `skills/create-website.md`."""
    return f"{SKILLS}/{Path(note).parts[1]}.md" if is_skill_file(note) else note


def skill_of_link(target: str) -> str:
    """The name of the skill a link names by its path, `skills/create-website/SKILL`; "" for any other link."""
    linked_note = target.strip().removesuffix(".md") + ".md"
    return Path(linked_note).parts[1] if is_skill_file(linked_note) else ""


def breadcrumb(kb: Path, note: str) -> list[str]:
    """The note's folders and name inside the KB, as the KB screen shows them, in Unicode's normalization form C (NFC):
    the KB's own name stays out, since a top folder can share it."""
    return folders_and_name(shown_path(unicodedata.normalize("NFC", note)))


def shown_note(kb: Path, note: str, exists: bool) -> dict:
    """A note as a page shows it: one the KB lacks has a path and no content."""
    return {"path": note, "exists": exists, "breadcrumb": breadcrumb(kb, note),
            "content": (kb / note).read_text(encoding="utf-8", errors="replace") if exists else None,
            "url": screen_address(note) if exists else None}


def from_folder(folder: str, target: str) -> str:
    """The path from the KB's root of a link target that starts with `./` or `../`, read from the linking note's
    `folder`; any other target as it is."""
    if not target.startswith(("./", "../")):
        return target
    folder_names = folder.split("/") if folder else []
    while target.startswith(("./", "../")):
        step, _, target = target.partition("/")
        if step == "..":
            folder_names = folder_names[:-1]
    return "/".join([*folder_names, target])


def link_destination(target: str, linking_note: str, notes_by_name: dict[str, list[str]]) -> str | None:
    """The note a link reaches, as Obsidian finds it: the note at that path, else the note whose path ends with it, the
    linking note's folder first and then the shortest path."""
    folder = comparable(linking_note.rpartition("/")[0])
    path = from_folder(folder, comparable(target.strip()).removesuffix(".md")) + ".md"
    namesakes = notes_by_name.get(path.rpartition("/")[2].removesuffix(".md"), [])
    for note in namesakes:
        if comparable(note) == path.removeprefix("/"):
            return note
    ending_notes = [note for note in namesakes if comparable(note).endswith(path) and not path.startswith("/")]
    return min(ending_notes, key=lambda note: (not comparable(note).startswith(folder), len(note), note), default=None)


def new_note_path(kb: Path, target: str, linking_note: str) -> str:
    """Where Obsidian creates the note of a link that reaches none: at the link's own path, or for a bare name in the
    folder its `newFileLocation` setting gives new notes."""
    linking_folder = linking_note.rpartition("/")[0]
    names = [safe_name(name) for name in from_folder(linking_folder, target.strip().removesuffix(".md")).split("/")]
    if "/" not in target:
        settings = obsidian_settings(kb)
        folder = {"current": linking_folder, "folder": str(settings.get("newFileFolderPath") or "").strip("/")}.get(
            str(settings.get("newFileLocation")), "")
        names = [folder if folder in readable_folders(kb) else "", *names]
    return "/".join(name for name in names if name) + ".md"


def follow_link(kb: Path, target: str, linking_note: str) -> dict:
    """The note a link opens, or an empty one where Obsidian would create it. `refused` holds the reason when the link
    opens neither: it leads to a folder kulmine skips, or to a file that is no note."""
    if not target.strip():
        raise Invalid("This link has no note name.")
    note = link_destination(target, linking_note, note_index(kb, every_folder=True))
    name = target.strip().rpartition("/")[2]
    if note is None and Path(name).suffix and files_named(kb, name):
        return {"refused": f"{name} is a file, not a note. Open it on the KB screen."}
    path = note or own_spelling(kb, new_note_path(kb, target, linking_note))
    for skipped in excluded(kb):
        if path == skipped:
            return {"refused": f"{Path(path).stem} is private."}
        if path.startswith(skipped + "/"):
            return {"refused": f"{Path(path).stem} is in {skipped}, a private folder."}
    return shown_note(kb, path, note is not None)


def term_notes(kb: Path, terms: list[dict]) -> list[dict]:
    """For each term `{name, aliases, folder}`, the KB's note named like it or one of its aliases, or else the path
    a new note would get in `folder`. A new note is only proposed: `save_note` creates it."""
    notes_by_name = note_index(kb)
    kb_folders = readable_folders(kb)

    def notes_named(names: list[str]) -> list[str]:
        # A term names a concept: "Skill" is no `SKILL.md`.
        return [note for name in names for note in notes_by_name.get(comparable(name), []) if not is_kb_skill(note)]

    found = []
    for term in terms:
        name = str(term.get("name") or "").strip()
        folder = existing_folder(kb, str(term.get("folder") or ""), kb_folders)
        names = [name, *(str(alias).strip() for alias in term.get("aliases") or [])]
        # The note saved from a name lacks the characters Obsidian refuses in it.
        matches = notes_named(names) or notes_named([safe_name(name) for name in names])
        # A note inside the term's folder wins over a namesake elsewhere in the KB.
        matches.sort(key=lambda note: (not note.startswith(folder + "/") if folder else False, len(note)))
        note = matches[0] if matches else str(Path(folder) / (safe_name(name) + ".md"))
        found.append({"name": name, **shown_note(kb, note, bool(matches))})
    return found


def existing_folder(kb: Path, folder: str, kb_folders: list[str]) -> str:
    """The KB folder a term's `folder` names: the folder itself; else the longest KB folder its path ends with,
    which drops a leading KB name or a repeated path; else the one KB folder ending with its path. A folder the
    KB lacks stays as given, for a new topic; one outside the KB or in a folder kulmine skips becomes the KB's
    root."""
    folder = own_spelling(kb, folder.strip())
    if not folder or not inside(kb, kb / folder) or any(
            folder == skipped or folder.startswith(skipped + "/") for skipped in excluded(kb)):
        return ""
    folder_by_path = {comparable(kb_folder): kb_folder for kb_folder in kb_folders}
    names = comparable(folder).split("/")
    for start in range(len(names)):
        path_end = "/".join(names[start:])
        if path_end in folder_by_path:
            return folder_by_path[path_end]
    ending_folders = [kb_folder for path, kb_folder in folder_by_path.items() if path.endswith("/" + comparable(folder))]
    return ending_folders[0] if len(ending_folders) == 1 else folder


MIME_TYPE_BY_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml", ".bmp": "image/bmp", ".avif": "image/avif"}


OBSIDIAN_SETTINGS = Path(".obsidian") / "app.json"


def obsidian_settings(kb: Path) -> dict:
    """The settings the user changed in Obsidian for this KB; one left at its default is missing."""
    try:
        return json.loads((kb / OBSIDIAN_SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def attachment_folder(kb: Path) -> str:
    """The folder Obsidian puts new attachments in, from its `attachmentFolderPath` setting; empty for the KB root
    or a folder relative to each note."""
    folder = str(obsidian_settings(kb).get("attachmentFolderPath") or "").strip().strip("/")
    return "" if folder.startswith(".") else folder


def files_named(kb: Path, name: str) -> list[Path]:
    """The KB's files called `name`, outside the hidden folders."""
    found = []
    for parent, children, files in os.walk(kb):
        children[:] = [child for child in children if not child.startswith(".")]
        found.extend(Path(parent) / file for file in files if comparable(file) == comparable(name))
    return found


def embed_file(kb: Path, note: str, target: str) -> Path | None:
    """The image file an embed `target` of `note` shows, found as Obsidian finds it: the path from the KB's root,
    from the note's folder, from the attachment folder, else the file with that name anywhere in the KB, the one
    under the note's folder first. None when no image inside the KB matches."""
    target = urllib.parse.unquote(target.split("#", 1)[0].split("|", 1)[0]).strip().lstrip("/")
    if not target or Path(target).suffix.casefold() not in MIME_TYPE_BY_SUFFIX:
        return None
    note_folder = Path(note).parent
    candidates = [kb / target, kb / note_folder / target]
    if attachment_folder(kb):
        candidates.append(kb / attachment_folder(kb) / target)
    for candidate in candidates:
        if inside(kb, candidate) and candidate.is_file():
            return candidate.resolve()
    # A file under the note's own folder wins, then the one nearest the KB's root.
    namesakes = sorted(files_named(kb, Path(target).name),
                       key=lambda file: (not file.parent.relative_to(kb).is_relative_to(note_folder),
                                         len(file.relative_to(kb).parts), str(file)))
    namesakes_inside_kb = [file for file in namesakes if inside(kb, file)]
    return namesakes_inside_kb[0].resolve() if namesakes_inside_kb else None


def inside(kb: Path, path: Path) -> bool:
    resolved = path.resolve()
    return resolved.is_relative_to(kb.resolve()) and not is_hidden(resolved.relative_to(kb.resolve()))


def save_note(kb: Path, note: str, content: str, base: str | None, moved_from: str = "") -> dict:
    """Write a note of the KB, creating its folders. `base` is the content the editor started from, None for a new
    note: when the file no longer matches it, someone changed the note meanwhile and nothing is written. `moved_from`
    is the note's old path when the user moved it to another folder: the note leaves it. Logs `learn` for a new note,
    `move` for a moved one and `revise` for a changed one."""
    target = kb / note
    for path in (note, moved_from) if moved_from else (note,):
        if Path(path).suffix != ".md" or not path or not inside(kb, kb / path):
            raise Invalid(f"{path} is not a note of the KB.")
    moving = bool(moved_from) and moved_from != note
    if moving and is_skill_file(moved_from):
        raise Invalid(SKILL_STAYS.format(name=Path(moved_from).parts[1]))
    source = kb / moved_from if moving else target
    current = source.read_text(encoding="utf-8", errors="replace") if source.exists() else None
    if moving and current is None:
        raise Changed(f"{moved_from} is no longer in the KB. Reload the page.")
    if (moving or base is None) and target.exists():
        raise Changed(f"{note} already exists in the KB. Choose another folder or reload the page.")
    if current != base:
        raise Changed("This note changed in the KB. Reload the page to see the new text.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    if moving:
        source.unlink()
        append_log(kb, "move", note)
    if content != current:
        append_log(kb, "learn" if current is None else "revise", note)
    return {"path": note, "exists": True, "content": content, "url": screen_address(note),
            "breadcrumb": breadcrumb(kb, note)}


# The log: one line a change, `## [2026-04-02] learn | Finance/Quant/Sharpe ratio`, newest last, so that
# `grep "^## \[" log.md | tail` shows the notes the user learned or revised lately.
LOG = Path(".kulmine") / "log.md"
LOG_ENTRY = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] ")


def append_log(kb: Path, operation: str, note: str, today: datetime.date | None = None) -> None:
    log_file = kb / LOG
    log_file.parent.mkdir(parents=True, exist_ok=True)
    entry = f"## [{(today or datetime.date.today()).isoformat()}] {operation} | {note.removesuffix('.md')}"
    # A note edited from a page is written at every pause in the typing: its revisions of one day make one line.
    if log_entries(kb, 1) == [entry]:
        return
    header = "" if log_file.exists() else "# Log\n\nThe changes the user made to the KB, newest last.\n\n"
    with log_file.open("a", encoding="utf-8") as log:
        log.write(f"{header}{entry}\n")


def log_entries(kb: Path, n_of_entries: int) -> list[str]:
    try:
        lines = (kb / LOG).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line for line in lines if LOG_ENTRY.match(line)][-n_of_entries:] if n_of_entries else []


# A frontmatter opens with a `key:` line: a note that opens with `---` and then text starts with a horizontal rule.
FRONTMATTER = re.compile(r"\A---\n([\w-]+:.*?)\n---\n?", re.S)
# An item of a YAML list, which may start at the margin: `- a name`.
LIST_ITEM = re.compile(r"^(?:\s+-|-(?=\s))\s*(.*)$")
WORD = re.compile(r"[^\W_]+")
# A name of one or two capital letters ("R", "DD"), but no elided word ("C'è", "UN'ALTRA").
SHORT_NAME = re.compile(r"\b[A-Z]{1,2}\b(?!['’](?!s\b)\w)")
# Words too common to tell one note from another, in the two languages the notes are written in.
STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how i if in into is it its me my no not of on or our so
that the their them then there these they this to was we what when where which who why will with you your
al alla alle allo agli che chi con come cosa da dal dalla dei del della delle di e gli ho il in la le lo ma mi
nel nella non o per perché più quando quello questa questo se si sono su sul sulla tra un una uno voglio vorrei
anche ancora avere essere fare usare posso devo dove ogni solo tutto tutti così
""".split())
# How many times a word of each part of a note counts: the title, the aliases and the summary say what a note is about.
FIELD_WEIGHTS = {"title": 3, "aliases": 3, "summary": 2, "headings": 2, "body": 1}
HEADING = re.compile(r"(?m)^#{1,6}\s+(.*)$")
BM25_K1 = 1.2
BM25_B = 0.75
# A match below this share of the best score is about something else.
MIN_SHARE_OF_BEST = 0.5


def words(text: str) -> list[str]:
    """The text's words for search: lowercased, at least three letters long or two with a digit ("3d", "s3"), stopwords
    out."""
    return [word for word in WORD.findall(comparable(text))
            if (len(word) >= 3 or len(word) == 2 and any(character.isdigit() for character in word))
            and word not in STOPWORDS]


def short_names(text: str) -> list[str]:
    """The names of one or two letters in the text, lowercased. Only their capitals tell them from a word."""
    return [name for name in (match.lower() for match in SHORT_NAME.findall(text)) if len(name) == 2 or name not in STOPWORDS]


def short_words(skill_name: str) -> list[str]:
    """The words of two letters in the name of a skill, stopwords out: its small letters hide the names among them ("ui")."""
    return [word for word in WORD.findall(comparable(skill_name)) if len(word) == 2 and word not in STOPWORDS]


def title_words(note: str) -> list[str]:
    """The words of the note's name and folders. The folder of the KB skills says nothing about any of them."""
    if is_kb_skill(note):
        return [*words(note_name(note)), *short_words(note_name(note))]
    return words(" ".join(folders_and_name(note)))


def unquote(value: str) -> str:
    """A YAML scalar as written in a frontmatter: a double-quoted one read as JSON, a single-quoted or bare one as it
    is."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return str(json.loads(value))
        except ValueError:
            pass
    return value.strip("'\"")


# An entry of the `metadata` of a skill, indented under its key: `  aliases: "build a website, landing page"`.
METADATA_ENTRY = re.compile(r"^\s+([\w-]+):\s*(.*)$")


def frontmatter(text: str) -> dict[str, object]:
    """The note's frontmatter fields kulmine reads: `summary`, a string, and `aliases`, a list of strings, written
    inline (`aliases: [a, b]`) or as a YAML list. A skill keeps them where the Agent Skills format has room for them: its
    `description` is the summary, and the `aliases` of its `metadata` are one string. Other fields and other YAML forms are
    ignored."""
    match = FRONTMATTER.match(text)
    fields: dict[str, object] = {}
    if not match:
        return fields
    key, skill_fields = "", {}
    for line in match.group(1).splitlines():
        entry = METADATA_ENTRY.match(line)
        if entry and key == "metadata":
            if entry.group(1) == "aliases":
                fields["aliases"] = [alias.strip() for alias in unquote(entry.group(2)).split(",") if alias.strip()]
            continue
        item = LIST_ITEM.match(line)
        if key == "description" and line[:1].isspace():
            skill_fields[key] = f"{skill_fields[key]} {line.strip()}".strip()
            continue
        if item and key == "aliases":
            fields.setdefault("aliases", []).append(unquote(item.group(1)))  # type: ignore[union-attr]
            continue
        field = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not field:
            continue
        key, value = field.group(1).casefold(), field.group(2).strip()
        if key == "summary":
            fields["summary"] = unquote(value)
        elif key == "aliases":
            inline = value.strip("[]")
            fields["aliases"] = [unquote(alias) for alias in inline.split(",") if alias.strip()]
        elif key in ("name", "description"):
            # A long value goes on in the lines below, after `>` or `|`.
            skill_fields[key] = "" if value in (">", ">-", "|", "|-") else unquote(value)
    # A web clipper writes a `description` too, never beside a `name`.
    if len(skill_fields) == 2:
        fields.setdefault("summary", skill_fields["description"])
    return fields


def with_fields(text: str, note_summary: str, aliases: list[str]) -> str:
    """The note's text with `summary` and `aliases` set in its frontmatter: the summary replaces the old one, the
    aliases join the old ones, and every other field and line stays as it was. A note with no frontmatter gets one."""
    old_aliases = list(frontmatter(text).get("aliases") or [])  # type: ignore[arg-type]
    merged_aliases = old_aliases + [alias for alias in aliases
                                    if comparable(alias) not in {comparable(old) for old in old_aliases}]
    match = FRONTMATTER.match(text)
    kept_lines, skipping = [], False
    for line in (match.group(1).splitlines() if match else []):
        if re.match(r"^(summary|aliases):", line, re.I):
            skipping = True
            continue
        if skipping and LIST_ITEM.match(line):
            continue
        skipping = False
        kept_lines.append(line)
    new_lines = []
    if note_summary:
        new_lines.append("summary: " + json.dumps(note_summary, ensure_ascii=False))
    if merged_aliases:
        new_lines.append("aliases:")
        new_lines += ["  - " + json.dumps(alias, ensure_ascii=False) for alias in merged_aliases]
    body = text[match.end():] if match else text
    if not kept_lines and not new_lines:
        return body
    return "---\n" + "\n".join(new_lines + kept_lines) + "\n---\n" + body


def note_fields(text: str) -> dict[str, str]:
    """The note's text split into the parts `FIELD_WEIGHTS` weighs, the title aside."""
    fields = frontmatter(text)
    body = FRONTMATTER.sub("", text)
    return {"aliases": " ".join(fields.get("aliases") or []), "summary": str(fields.get("summary") or ""),  # type: ignore[arg-type]
            "headings": " ".join(HEADING.findall(body)), "body": body}


def searchable_text(kb: Path, note: str) -> str:
    """The note's text, for a page the words a reader sees on it."""
    import note_text  # noqa: PLC0415

    text = (kb / note).read_text(encoding="utf-8", errors="replace")
    return note_text.words_of_html(text) if note_text.is_html(note) else text


def note_names(note: str, text: str) -> list[str]:
    """The names of a note with this text: its own (`note_name`) and its aliases."""
    return [note_name(note), *(frontmatter(text).get("aliases") or [])]  # type: ignore[misc]


def note_words(note: str, text: str) -> list[str]:
    """The words of a note with this `searchable_text`, each repeated as often as its part of the note weighs
    (`FIELD_WEIGHTS`). A name of one or two letters counts when it is the note's whole name, not a part of it as in
    "PR curve"."""
    whole_short_names = [name.lower() for name in note_names(note, text) if short_names(name) == [name.lower()]]
    found = (title_words(note) + whole_short_names) * FIELD_WEIGHTS["title"]
    for field, field_text in note_fields(text).items():
        found += words(field_text) * FIELD_WEIGHTS[field]
    return found


@functools.lru_cache(maxsize=4096)
def counted_words(note: str, text: str) -> collections.Counter:
    """How often each of the `note_words` occurs. A process that searches the KB again counts only the notes changed since."""
    return collections.Counter(note_words(note, text))


def summary(kb: Path, note: str) -> str:
    """The note's one-line summary from its frontmatter, or "" when it has none."""
    try:
        return str(frontmatter((kb / note).read_text(encoding="utf-8", errors="replace")).get("summary") or "")
    except OSError:
        return ""


def test_set(files: list[Path], kb: Path) -> list[dict]:
    """The cases of the test-set file matching the KB's folders: the KB holds the most of its expected notes. The first file wins
    a tie. The agent's branch moves its test set with its notes, so its file matches once the user takes the agent's tree."""
    def n_of_notes_found(cases: list[dict]) -> int:
        return sum((kb / note).is_file() for case in cases for note in case.get("expected") or [])

    existing_files = [file for file in files if file.is_file()] or files[:1]
    return max((json.loads(file.read_text(encoding="utf-8")) for file in existing_files), key=n_of_notes_found)


def evaluate(kb: Path, cases: list[dict], n_of_notes: int = 5) -> dict:
    """How well `search` finds the expected notes of each case `{query, expected, kind}`: `recall` is the share of
    cases whose first expected note is among the first `n_of_notes` results (a case expecting none passes when search
    returns none), `mrr` the mean of 1/rank of that note. `misses` lists the failed cases with what search returned."""
    hits, reciprocal_ranks, misses = 0, [], []
    by_kind: dict[str, list[int]] = {}
    for case in cases:
        found = [match["path"] for match in search(kb, case["query"], n_of_notes)]
        expected = case.get("expected") or []
        if expected:
            rank = next((i + 1 for i, path in enumerate(found) if path in expected), 0)
        else:
            rank = 0 if found else 1
        hits += bool(rank)
        reciprocal_ranks.append(1 / rank if rank else 0)
        by_kind.setdefault(case.get("kind") or "other", []).append(bool(rank))
        if not rank:
            misses.append({"query": case["query"], "expected": expected, "found": found})
    n_of_cases = max(len(cases), 1)
    return {"n_of_cases": len(cases), "recall": round(hits / n_of_cases, 3),
            "mrr": round(sum(reciprocal_ranks) / n_of_cases, 3),
            "recall_by_kind": {kind: round(sum(passed) / len(passed), 3) for kind, passed in sorted(by_kind.items())},
            "misses": misses}


# Reciprocal rank fusion: a note's fused score is the sum of 1/(RRF_K + rank) over the rankings that list it.
RRF_K = 60
# Cosine similarities to the query, tuned for multilingual-e5-large on the test set of `kb.py eval`: a note found
# by meaning alone needs MIN_SIMILARITY, a note found by its words needs MIN_SIMILARITY_OF_WORD_MATCH, so a message
# on another subject that shares a few words with a note still finds nothing.
MIN_SIMILARITY = float(os.environ.get("KULMINE_MIN_SIMILARITY") or 0.855)
MIN_SIMILARITY_OF_WORD_MATCH = float(os.environ.get("KULMINE_MIN_SIMILARITY_OF_WORD_MATCH") or 0.825)
# The agent's notes are few and the hook lists them apart as weaker, so a note close in meaning across languages (an
# English lesson for an Italian message scores about 0.82) still comes back.
MIN_SIMILARITY_OF_AGENT_NOTE = float(os.environ.get("KULMINE_MIN_SIMILARITY_OF_AGENT_NOTE") or 0.8)
EVERY_NOTE = 1_000_000
# The note with the tools, guides and people of a field: it holds the words of every subject of the field, so by its words
# alone it would rank above the note explaining the subject.
RESOURCES = "0-resources.md"
# The note at the top of the KB that tells the folder of a new note, in English or Italian. It holds the words of every field.
MAPS = {"0-map.md", "0-mappa.md"}


def search(kb: Path, query: str, n_of_notes: int = 5, by_meaning: bool = True, agents: bool = False) -> list[dict]:
    """The notes of the KB that best match `query`, best first: the word ranking (`word_scores`) fused with the
    ranking by meaning of the embedding server (`semantic.query`), when one runs, by reciprocal rank fusion, each
    gated by its similarity threshold. The notes the query is about (`name_match`) come first, whatever their
    similarity: a word or a short question scores low against a whole note. A note the query names in passing
    (`spelled_names`) passes the gate too when its name has several words, or is one technical word and the note is in
    the tenth of the KB closest in meaning. An everyday word names no note: "calcola il drawdown della strategia" names
    one, "unisci tutto su main" none. A field's `RESOURCES` come below its notes, unless the query is about them, and
    the KB's map (`MAPS`) comes only when the query names it. With `agents`, the notes the agent added or changed on its
    own branch (`ai_copy.agent_notes`), ranked the same way among every note of that branch, each `path` relative to the
    AI copy."""
    searched_folder, among = kb, None
    if agents:
        import ai_copy  # noqa: PLC0415

        try:
            among = ai_copy.agent_notes(kb)
        except ai_copy.Invalid:
            return []
        if not among:
            return []
        searched_folder = ai_copy.copy_path(kb)
    scored_notes = word_scores(searched_folder, query, among)
    unnamed_maps = MAPS - {match["path"] for match in scored_notes if match["name_match"] or match["spelled_names"]}
    scored_notes = [match for match in scored_notes if match["path"] not in unnamed_maps]
    # Without its name in the query a note needs half the best score: a query that shares one stray word with it finds nothing.
    min_score = max((match["score"] for match in scored_notes), default=0) * MIN_SHARE_OF_BEST
    by_words = sorted((match for match in scored_notes if is_surely_named(match) or has_technical_name(match)
                       or match["score"] >= min_score), key=is_unnamed_resources)[:n_of_notes * 4]
    by_similarity = None
    if by_meaning and words(query):
        import semantic  # noqa: PLC0415

        by_similarity = semantic.query(kb, query, EVERY_NOTE, "ai" if agents else "kb")
        by_similarity = [match for match in by_similarity or [] if match["path"] not in unnamed_maps
                         and (among is None or match["path"] in among)]
    if not by_similarity:
        return by_words[:n_of_notes]
    similarity_by_note = {match["path"]: match["similarity"] for match in by_similarity}
    min_similarity = MIN_SIMILARITY_OF_AGENT_NOTE if agents else MIN_SIMILARITY
    min_similarity_of_word_match = MIN_SIMILARITY_OF_AGENT_NOTE if agents else MIN_SIMILARITY_OF_WORD_MATCH
    close_notes = [match for match in by_similarity if match["similarity"] >= min_similarity][:n_of_notes * 4]
    # The agent's notes are too few for a place among the closest to mean anything: they keep to their threshold.
    closest_paths = [] if agents else [match["path"] for match in by_similarity[:max(n_of_notes * 2, len(by_similarity) // 10)]]
    word_matches = [match for match in scored_notes if is_surely_named(match)
                    or match["path"] in closest_paths and has_technical_name(match)
                    or match["path"] in closest_paths[:n_of_notes * 2] and has_acronym(match, query)
                    or match in by_words and similarity_by_note.get(match["path"], 0.0) >= min_similarity_of_word_match]
    fused_score_by_note: dict[str, float] = {}
    for ranking in (word_matches, close_notes):
        for rank, match in enumerate(sorted(ranking, key=is_unnamed_resources), 1):
            fused_score_by_note[match["path"]] = fused_score_by_note.get(match["path"], 0.0) + 1 / (RRF_K + rank)
    name_match_by_note = {match["path"]: match["name_match"] for match in word_matches}
    ranked_notes = sorted(fused_score_by_note, key=lambda note: (-name_match_by_note.get(note, 0.0), Path(note).name == RESOURCES,
                                                                 -fused_score_by_note[note]))[:n_of_notes]
    return [{"path": note, "score": round(fused_score_by_note[note], 4), "name_match": name_match_by_note.get(note, 0.0)}
            for note in ranked_notes]


def name_words(text: str) -> set[str]:
    """The words that name a note: the text's search words and its names of one or two letters ("R", "DD")."""
    return {*words(text), *short_names(text)}


def is_unnamed_resources(match: dict) -> bool:
    """Whether the match is a field's `RESOURCES` and the query is about something else."""
    return Path(match["path"]).name == RESOURCES and not match.get("name_match")


def is_surely_named(match: dict) -> bool:
    """Whether the query is about the note, or holds a name of it of several words."""
    return bool(match["name_match"]) or any(len(name_words(name)) > 1 for name in match["spelled_names"])


def has_technical_name(match: dict) -> bool:
    """Whether the query holds a name of the note with a word too rare to be an everyday one ("drawdown")."""
    import semantic  # noqa: PLC0415

    return any(not semantic.is_everyday_word(word) for name in match["spelled_names"] for word in WORD.findall(name))


def has_acronym(match: dict, query: str) -> bool:
    """Whether the query holds a name of the note in capitals, as the note spells it ("R", "MA")."""
    return any(name.isupper() and re.search(rf"\b{re.escape(name)}\b", query) for name in match["spelled_names"])


def name_match(names: list[str], query: str) -> float:
    """How closely the query names the note with these `note_names`: 1 for a whole name ("PCA"), the share of
    words in common for a short question on it ("spiegami la PCA") or a part of it ("sharpe" for "Sharpe ratio"), and 0
    when the name makes up less than half the query."""
    query_words, spelled_query = name_words(query), WORD.findall(comparable(query))
    closest_match = 0.0
    for name in names:
        # A name too short for `name_words` ("k-NN") matches as a whole.
        if spelled_query and WORD.findall(comparable(name)) == spelled_query:
            return 1.0
        own_words = name_words(name)
        n_of_shared = len(own_words & query_words)
        if n_of_shared == min(len(own_words), len(query_words)) and 2 * n_of_shared >= len(query_words) > 0:
            closest_match = max(closest_match, n_of_shared / max(len(own_words), len(query_words)))
    return closest_match


def spelled_names(names: list[str], query: str) -> list[str]:
    """The names the query spells in full. A name that opens or closes with a symbol ("--variable", "C++") needs its symbols
    too: without them it reads as a common noun."""
    query_words, spelled_query = name_words(query), WORD.findall(comparable(query))
    found = []
    for name in names:
        own_words, spelled_name = name_words(name), WORD.findall(comparable(name))
        has_outer_symbols = bool(re.search(r"^[^\w\s]|[^\w\s]$", name))
        if own_words and own_words <= query_words and (not has_outer_symbols or comparable(name) in comparable(query)) and any(
                spelled_query[start:start + len(spelled_name)] == spelled_name for start in range(len(spelled_query))):
            found.append(name)
    return found


def word_scores(kb: Path, query: str, among: set[str] | None = None) -> list[dict]:
    """The notes of the KB that hold the words of `query`, best first, scored by BM25 (the standard full-text
    ranking): a query word counts more the rarer it is across the notes and the more often the note uses it, less in a
    long note. The notes the query is about (`name_match`) come first. Any other note qualifies when the query holds
    its name, its title holds a query word or its text holds two. With `among`, only those notes come back, while the
    rarity of each word still counts every note."""
    query_words = name_words(query)
    kb_notes = notes(kb, suffixes=SEARCHED_SUFFIXES)
    if not query.strip() or not kb_notes:
        return []
    counts_by_note, names_by_note = {}, {}
    for note in kb_notes:
        try:
            text = searchable_text(kb, note)
        except OSError:
            continue
        counts_by_note[note], names_by_note[note] = counted_words(note, text), note_names(note, text)
    n_of_documents = len(counts_by_note)
    average_length = sum(sum(counts.values()) for counts in counts_by_note.values()) / max(n_of_documents, 1) or 1
    n_of_notes_by_word = {word: sum(1 for counts in counts_by_note.values() if word in counts) for word in query_words}
    scored_notes = []
    for note, counts in counts_by_note.items():
        if among is not None and note not in among:
            continue
        length = sum(counts.values())
        score = 0.0
        matched_words = []
        for word in query_words:
            frequency = counts.get(word, 0)
            if not frequency:
                continue
            n_of_containing = n_of_notes_by_word[word]
            inverse_frequency = math.log(1 + (n_of_documents - n_of_containing + 0.5) / (n_of_containing + 0.5))
            score += inverse_frequency * frequency * (BM25_K1 + 1) / (
                frequency + BM25_K1 * (1 - BM25_B + BM25_B * length / average_length))
            matched_words.append(word)
        closeness, names_in_query = name_match(names_by_note[note], query), spelled_names(names_by_note[note], query)
        if closeness or names_in_query or len(matched_words) >= 2 or query_words & set(title_words(note)):
            scored_notes.append({"path": note, "score": round(score, 2), "words": sorted(matched_words), "name_match": closeness,
                                 "spelled_names": names_in_query})
    return sorted(scored_notes, key=lambda match: (-match["name_match"], -match["score"]))


CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
# Inside a table a link writes its pipe as `\|`.
WIKILINK = re.compile(r"!?\[\[([^\]|#^\\]+)(?:[#^][^\]|]*)?\\?(?:\|[^\]]*)?\]\]")
STUB_CHARS = 120
# A name or alias found in more notes than this is a common word ("todo", "range"), not a pointer to one note.
MAX_NOTES_NAMING = 5


def lint(kb: Path, folder: str = "") -> dict:
    """The gaps the links, names and lengths of the notes of the KB, or of `folder`, show, outside the folders the
    lint skips: `unresolved` maps each link to a missing note (a concept the user named and never wrote down) to the
    notes that name it; `stubs` lists the notes with almost no text; `orphans` maps each note no other note links to,
    and that another note names in its text, to the notes that name it, where a link to it fits (an orphan nothing
    names has nowhere to be linked from, and the user finds it by its folder); `duplicate_names` maps a name several
    notes share and some link uses alone, which makes that link ambiguous, to those notes; `shared_aliases` maps an
    alias two notes claim, as an alias or as a file name, to those notes; `without_summary` the notes
    with no summary in their frontmatter, which the search ranks only by their words."""
    if folder and not (kb / folder).is_dir():
        raise Invalid(f"{folder} is not a folder of the KB.")
    lint_skipped = [Path(f).parts for f in excluded(kb, LINT_SKIPPED)]

    def is_lint_skipped(note: str) -> bool:
        return any(Path(note).parts[:len(parts)] == parts for parts in lint_skipped)

    if folder and is_lint_skipped(folder + "/"):
        raise Invalid(f"The lint skips {folder}. Run `kulmine kb lint-include {folder}` first.")
    linted_notes = [note for note in notes(kb, folder) if not is_lint_skipped(note)]
    notes_by_name = note_index(kb, every_folder=True)

    linked_notes: set[str] = set()
    bare_targets: set[str] = set()
    plain_texts: dict[str, str] = {}
    aliases_by_note: dict[str, list[str]] = {}
    for note in notes(kb):
        try:
            text = (kb / note).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not is_lint_skipped(note):
            aliases_by_note[note] = [str(alias).strip() for alias in frontmatter(text).get("aliases") or []
                                if str(alias).strip()]
        text = CODE.sub("", text)
        # An archived note is no place to link an orphan from: the user asked the lint to leave it alone.
        if not is_lint_skipped(note):
            plain_texts[note] = comparable(WIKILINK.sub(" ", FRONTMATTER.sub("", text)))
        for target in WIKILINK.findall(text):
            if "/" not in target:
                bare_targets.add(comparable(target.strip().removesuffix(".md")))
            reached = link_destination(target, note, notes_by_name)
            if reached and reached != note:
                linked_notes.add(reached)

    def notes_naming(orphan: str) -> list[str]:
        """The other notes whose text names the orphan by its name or one of its aliases, as a whole phrase."""
        names = list(aliases_by_note.get(orphan, []))
        if is_kb_skill(orphan):
            names.append(note_name(orphan))
        # A file name several notes share (README, intro) is a folder's convention, not the name of one note.
        elif len(notes_by_name.get(comparable(Path(orphan).stem), [])) == 1:
            names.append(Path(orphan).stem)
        naming: set[str] = set()
        for name in {comparable(name.strip()) for name in names if len(name.strip()) >= 3}:
            name_pattern = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)")
            matching_notes = [note for note, text in plain_texts.items()
                              if note != orphan and name in text and name_pattern.search(text)]
            if len(matching_notes) <= MAX_NOTES_NAMING:
                naming.update(matching_notes)
        return sorted(naming)
    unresolved: dict[str, list[str]] = {}
    # One missing note keeps the first spelling met.
    spellings: dict[str, str] = {}
    stubs, without_summary = [], []
    for note in linted_notes:
        text = (kb / note).read_text(encoding="utf-8", errors="replace")
        for target in WIKILINK.findall(CODE.sub("", text)):
            if Path(target).suffix not in ("", ".md") or link_destination(target, note, notes_by_name) is not None:
                continue
            spelling = spellings.setdefault(comparable(target.strip()), target.strip())
            naming_notes = unresolved.setdefault(spelling, [])
            if note not in naming_notes:
                naming_notes.append(note)
        if len(re.sub(r"(?m)^#+ .*$|\s", "", FRONTMATTER.sub("", text))) < STUB_CHARS:
            stubs.append(note)
        if not frontmatter(text).get("summary"):
            without_summary.append(note)
    # An alias claimed by two notes, as an alias or as a file name, points the reader and the lint at both.
    notes_by_claimed_name: dict[str, set[str]] = {}
    for note, aliases in aliases_by_note.items():
        for name in {comparable(name) for name in (note_name(note), *aliases)}:
            notes_by_claimed_name.setdefault(name, set()).add(note)
    shared_aliases = {alias: sorted(notes_by_claimed_name[comparable(alias)])
                      for alias in sorted({alias for note in linted_notes for alias in aliases_by_note.get(note, [])},
                                          key=comparable)
                      if len(notes_by_claimed_name[comparable(alias)]) > 1}
    return {"folder": folder, "n_of_notes": len(linted_notes),
            "unresolved": dict(sorted(unresolved.items(), key=lambda pair: (-len(pair[1]), comparable(pair[0])))),
            "stubs": sorted(stubs),
            "orphans": {note: naming for note in linted_notes
                        if note not in linked_notes and (naming := notes_naming(note))},
            "duplicate_names": {Path(paths[0]).stem: sorted(paths) for name, paths in sorted(note_index(kb).items())
                                if len(paths) > 1 and name in bare_targets
                                and any(path in linted_notes for path in paths)},
            "shared_aliases": shared_aliases, "without_summary": sorted(without_summary)}


def snapshot() -> dict:
    kb = connected()
    if kb is None:
        return {"kb": None, "obsidian_folders": obsidian_folders()}
    return {"kb": str(kb), "name": kb.name, "excluded": excluded(kb),
            "lint_skipped": excluded(kb, LINT_SKIPPED), "n_of_notes": len(notes(kb)), "folders": folders(kb)}


def pick(known_folders: list[str]) -> str:
    """Ask in the terminal which of the folders Obsidian has opened to connect; "" when there is none to pick or no terminal."""
    if not known_folders:
        print("Obsidian has opened no folder on this computer: run `kulmine kb connect PATH`.", file=sys.stderr)
        return ""
    for number, known in enumerate(known_folders, 1):
        print(f"{number}. {Path(known).name}  ({known})")
    if not sys.stdin.isatty():
        print("Run `kulmine kb connect PATH` with one of these paths.", file=sys.stderr)
        return ""
    try:
        answer = input(f"KB to connect [1-{len(known_folders)}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        answer = ""
        print()
    if not answer:
        print("No KB connected.", file=sys.stderr)
        return ""
    if not answer.isdigit() or not 1 <= int(answer) <= len(known_folders):
        print(f"{answer} is not one of the numbers above.", file=sys.stderr)
        return ""
    return known_folders[int(answer) - 1]


def ai_command(kb: Path, options: argparse.Namespace) -> int:
    """Run a `kb ai` command: open the AI copy and print its folder, make its branch equal to GitHub's, or move its old skill
    notes to today's folder and format."""
    import ai_copy  # noqa: PLC0415

    try:
        if options.ai_command == "sync":
            ai_copy.ensure_copy(kb)
            ai_copy.sync(kb, first_push=True)
            print("AI KB is the same here and on GitHub.")
        elif options.ai_command == "skills":
            import kb_skills  # noqa: PLC0415

            print(json.dumps(kb_skills.move_old_notes(kb), ensure_ascii=False, indent=2))
        else:
            print(ai_copy.open_copy(kb)["copy"])
    except ai_copy.Invalid as error:
        raise Invalid(str(error)) from error
    return 0


def ids_command(kb: Path) -> int:
    """Give every note an id and say how to undo it."""
    import ai_copy  # noqa: PLC0415
    import kb_ids  # noqa: PLC0415

    try:
        given = kb_ids.give_ids(kb)
    except ai_copy.Invalid as error:
        raise Invalid(str(error)) from error
    print(f"{given['n_of_notes']} notes got an id." if given["n_of_notes"] else "Every note has its id already.")
    if given["commit"]:
        print(f"To remove the ids: git -C {shlex.quote(str(kb))} revert {given['commit'][:10]}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine kb", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", metavar="{show,connect,notes,search,log,lint,exclude,include,lint-skip,lint-include,eval,ids,ai}")
    commands.add_parser("show", help="print the connected KB, the folders kulmine and the lint skip and the number of notes as "
                                     "JSON (default)")
    connecting = commands.add_parser("connect", help="connect the KB at PATH")
    connecting.add_argument("path", nargs="?", help="the KB's folder (default: pick one of the folders Obsidian has opened)")
    listing = commands.add_parser("notes", help="print the path of every note, or of FOLDER's, one per line")
    listing.add_argument("folder", nargs="?", default="")
    searching = commands.add_parser("search", help="print the paths of the notes that best match QUERY, best first")
    searching.add_argument("query", nargs="+")
    searching.add_argument("-n", type=int, default=5, help="at most how many (default 5)")
    searching.add_argument("--agents", action="store_true",
                           help="search the notes the agent wrote in its own branch, in the AI copy")
    logging = commands.add_parser("log", help="print the latest notes saved from kulmine's pages, newest last")
    logging.add_argument("-n", type=int, default=20, help="how many, at least 1 (default 20)")
    linting = commands.add_parser("lint", help="print the gaps with a fix (links to missing notes, stubs, orphans "
                                               "another note names, duplicate names a link uses, aliases two notes "
                                               "claim, notes without a summary) of FOLDER or of every note, outside the folders the lint "
                                               "skips, as JSON")
    linting.add_argument("folder", nargs="?", default="")
    linting.add_argument("--ai", action="store_true", help="lint the agent's branch, in the AI copy, instead of your "
                                                           "kb")
    excluding = commands.add_parser("exclude", help="add FOLDER, a folder or a note, to the folders and notes kulmine skips")
    excluding.add_argument("folder", nargs="+")
    including = commands.add_parser("include", help="remove FOLDER from the folders kulmine skips")
    including.add_argument("folder", nargs="+")
    lint_skipping = commands.add_parser("lint-skip", help="add FOLDER to the folders the lint skips, like an archive; "
                                                          "search still reads them")
    lint_skipping.add_argument("folder", nargs="+")
    lint_including = commands.add_parser("lint-include", help="remove FOLDER from the folders the lint skips")
    lint_including.add_argument("folder", nargs="+")
    evaluating = commands.add_parser("eval", help="measure the search on a JSON test set of {query, expected, kind} "
                                                  "(default: .kulmine/search-eval.json of your KB or of the agent's "
                                                  "branch, the one whose expected notes your KB holds)")
    evaluating.add_argument("cases", nargs="?", default="")
    commands.add_parser("ids", help="give every note an id, in one commit, so a rename or a move never separates your "
                                    "version of a note from the agent's")
    ai_parser = commands.add_parser("ai", help="the agent's own branch of the KB, in the AI copy (`ai -h`)")
    ai_commands = ai_parser.add_subparsers(dest="ai_command", metavar="{path,sync,skills}")
    ai_commands.add_parser("path", help="bring your latest notes into the agent's branch and print the AI copy's "
                                        "folder, where the agent writes (default)")
    ai_commands.add_parser("sync", help="send the agent's commits to the KB's GitHub repository and bring in the "
                                        "ones made on another computer or in a cloud session")
    ai_commands.add_parser("skills", help=f"move the notes of {OLD_SKILLS}/ in the agent's branch to {SKILLS}/, in the Agent "
                                          "Skills format, with the links to them, in one commit, and print as JSON the "
                                          "descriptions left to write")
    options = parser.parse_args(argv)
    try:
        if options.command == "connect":
            path = options.path or pick(obsidian_folders())
            if not path:
                return 1
            import ai_copy  # noqa: PLC0415
            import cloud_kb  # noqa: PLC0415
            from settings import is_cloud_session  # noqa: PLC0415

            if not is_cloud_session():
                print(f"Connected the KB {connect(path)}")
                return 0
            try:
                folder = cloud_kb.connect(Path(path).expanduser().resolve())
                print(f"Connected the KB {folder}")
                ai_copy.sync(folder)
            except (ai_copy.Invalid, cloud_kb.kb.Invalid) as error:
                raise Invalid(str(error)) from error
            return 0
        kb = connected()
        if kb is None:
            print("No KB connected. Run `kulmine kb connect PATH`.", file=sys.stderr)
            return 1
        if options.command == "ai":
            return ai_command(kb, options)
        if options.command == "ids":
            return ids_command(kb)
        if options.command == "search":
            import ai_copy  # noqa: PLC0415

            searched_folder = ai_copy.copy_path(kb) if options.agents else kb
            for match in search(kb, " ".join(options.query), options.n, agents=options.agents):
                print(searched_folder / match["path"])
            return 0
        if options.command == "log":
            if options.n < 1:
                print("-n takes a number of 1 or more.", file=sys.stderr)
                return 1
            entries = log_entries(kb, options.n)
            print("\n".join(entries) if entries else f"No change logged yet in {kb / LOG}.")
            return 0
        if options.command == "eval":
            import ai_copy  # noqa: PLC0415

            cases = test_set([Path(options.cases)] if options.cases else [kb / EVAL, ai_copy.copy_path(kb) / EVAL], kb)
            print(json.dumps(evaluate(kb, cases), ensure_ascii=False, indent=2))
            return 0
        if options.command == "lint":
            linted_kb = kb
            if options.ai:
                import ai_copy  # noqa: PLC0415

                linted_kb = ai_copy.copy_path(kb)
                if not (linted_kb / ".git").exists():
                    raise Invalid("AI KB doesn't exist yet. Run `kulmine kb ai path` first.")
            print(json.dumps(lint(linted_kb, own_spelling(linted_kb, options.folder)), ensure_ascii=False, indent=2))
            return 0
        if options.command == "notes":
            folder = own_spelling(kb, options.folder)
            if folder and not (kb / folder).is_dir():
                raise Invalid(f"{folder} is not a folder of the KB.")
            for note in notes(kb, folder):
                print(kb / note)
            return 0
        if options.command in ("exclude", "include"):
            asked = {own_spelling(kb, folder) for folder in options.folder}
            current = set(excluded(kb))
            save_excluded(kb, sorted(current | asked if options.command == "exclude" else current - asked))
        if options.command in ("lint-skip", "lint-include"):
            asked = {own_spelling(kb, folder) for folder in options.folder}
            current = set(excluded(kb, LINT_SKIPPED))
            save_excluded(kb, sorted(current | asked if options.command == "lint-skip" else current - asked),
                          LINT_SKIPPED)
            print(json.dumps({"lint_skipped": excluded(kb, LINT_SKIPPED)}, ensure_ascii=False, indent=2))
            return 0
        snapshot_now = snapshot()
        print(json.dumps({key: snapshot_now[key] for key in ("kb", "excluded", "lint_skipped", "n_of_notes")}, ensure_ascii=False,
                         indent=2))
        return 0
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    # The other modules of the app import `kb`: the command runs in that same module, so its exceptions are theirs.
    import kb as kb_module

    sys.exit(kb_module.main(sys.argv[1:]))
