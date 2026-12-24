#!/usr/bin/env python3
"""Connect the user's Obsidian vault to kulmine and read its notes.

`vault.py` prints the connected vault, the folders kulmine skips and the number of notes as JSON; `vault.py connect
[PATH]` connects the vault at PATH, or asks which of the vaults Obsidian knows to connect; `vault.py notes [FOLDER]`
prints the path of every note, one per line; `vault.py search QUERY` the notes that best match QUERY, the ones the agent
reads; `vault.py log` the notes saved last from kulmine's pages; `vault.py lint [FOLDER]` what the links between the
notes show; `vault.py exclude FOLDER...` and `vault.py include FOLDER...` change the folders kulmine skips;
`vault.py lint-skip FOLDER...` and `vault.py lint-include FOLDER...` the folders the lint skips.

The vault is the user's, not a project's: its path is kept in `$KULMINE_CONFIG_HOME/config.json`, by default
`${XDG_CONFIG_HOME:-~/.config}/kulmine/config.json`. kulmine reads every note of the vault outside the hidden folders
and outside the folders listed in `.kulmine/excluded.json` inside the vault, `{"folders": ["Health", "Journal"]}`: the
user keeps there what no session should read, like health records or a diary. Standard library only, Python 3.9 or
later.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import math
import os
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

CONFIG = Path(os.environ.get("KULMINE_CONFIG_HOME")
              or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kulmine") / "config.json"
EXCLUDED = Path(".kulmine") / "excluded.json"
# The folders the lint skips, the archive of closed courses or projects: search still reads them.
LINT_SKIPPED = Path(".kulmine") / "lint-skipped.json"
EVAL = Path(".kulmine") / "search-eval.json"
# Obsidian's own list of the vaults it has opened, on macOS, Linux and Windows.
OBSIDIAN_CONFIGS = [Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json",
                    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "obsidian" / "obsidian.json",
                    Path(os.environ.get("APPDATA") or Path.home()) / "obsidian" / "obsidian.json"]


class Invalid(Exception):
    pass


class Changed(Invalid):
    pass


def read_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def connected() -> Path | None:
    vault_path = read_config().get("vault")
    return Path(vault_path) if vault_path and Path(vault_path).is_dir() else None


def obsidian_vaults() -> list[str]:
    """The vaults Obsidian has opened on this computer, the most recently opened first."""
    for obsidian_config in OBSIDIAN_CONFIGS:
        try:
            known_vaults = json.loads(obsidian_config.read_text(encoding="utf-8"))["vaults"].values()
        except (OSError, ValueError, KeyError, AttributeError):
            continue
        found = sorted(known_vaults, key=lambda known: -(known.get("ts") or 0))
        return [known["path"] for known in found if Path(known.get("path") or "").is_dir()]
    return []


def connect(path: str) -> Path:
    vault = Path(path).expanduser().resolve()
    if not vault.is_dir():
        raise Invalid(f"{vault} is not a folder")
    (vault / EXCLUDED).parent.mkdir(parents=True, exist_ok=True)
    config = read_config()
    config["vault"] = str(vault)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return vault


def is_hidden(relative: Path) -> bool:
    return any(part.startswith(".") for part in relative.parts)


def folders(vault: Path) -> list[str]:
    """Every folder of the vault outside the hidden ones (`.obsidian`, `.kulmine`, `.trash`), the ones kulmine skips
    included: the vault screen offers them to exclude."""
    found = []
    for parent, children, _ in os.walk(vault):
        children[:] = sorted(child for child in children if not child.startswith("."))
        found.extend(str((Path(parent) / child).relative_to(vault)) for child in children)
    return sorted(found)


def excluded(vault: Path, listing: Path = EXCLUDED) -> list[str]:
    """The folders kulmine skips (or, with `listing` set to `LINT_SKIPPED`, the lint skips), the ones missing from the
    disk included: a cloud session's clone never has them, and a folder that comes back stays private."""
    try:
        listed = [own_spelling(vault, str(folder)) for folder in
                  json.loads((vault / listing).read_text(encoding="utf-8")).get("folders") or []]
    except (OSError, ValueError, AttributeError):
        return []
    return sorted({str(folder).strip("/") for folder in listed} - {""})


def save_excluded(vault: Path, excluded_folders: list[str], listing: Path = EXCLUDED) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ai_copy  # noqa: PLC0415

    if ai_copy.is_notes_only(vault):
        raise Invalid("a cloud session only reads the vault's settings: change them on your computer and push the vault")
    # A folder already listed can be missing from the disk: only the new ones have to exist.
    for folder in set(excluded_folders) - set(excluded(vault, listing)):
        target = (vault / folder).resolve()
        if (not folder or not (target.is_dir() or target.suffix == ".md" and target.is_file())
                or not target.is_relative_to(vault.resolve()) or is_hidden(Path(folder))):
            raise Invalid(f"{folder} is not a folder or a note of the vault")
    (vault / listing).parent.mkdir(parents=True, exist_ok=True)
    (vault / listing).write_text(json.dumps({"folders": sorted(set(excluded_folders))}, indent=2, ensure_ascii=False)
                                  + "\n", encoding="utf-8")


def readable_folders(vault: Path) -> list[str]:
    """The folders a note can go into: every folder outside the hidden ones and the ones kulmine skips."""
    skipped = excluded(vault)
    return [f for f in folders(vault) if not any(f == x or f.startswith(x + "/") for x in skipped)]


def notes(vault: Path, folder: str = "") -> list[str]:
    """Every note of the vault, or of `folder`, outside the hidden folders and the folders kulmine skips."""
    skipped = {Path(f).parts for f in excluded(vault)}
    if any(Path(folder).parts[:len(parts)] == parts for parts in skipped):
        return []
    found = []
    for parent, children, files in os.walk(vault / folder):
        relative = Path(parent).relative_to(vault)
        children[:] = sorted(child for child in children
                             if not child.startswith(".") and (relative / child).parts not in skipped)
        found.extend(str(relative / file) for file in files
                     if file.endswith(".md") and (relative / file).parts not in skipped)
    return sorted(found)


def obsidian_url(vault: Path, note: str) -> str:
    query = urllib.parse.urlencode({"vault": vault.name, "file": note.removesuffix(".md")}, quote_via=urllib.parse.quote)
    return f"obsidian://open?{query}"


UNSAFE_IN_NAMES = re.compile(r'[\\/:*?"<>|#^\[\]]')


def safe_name(name: str) -> str:
    """`name` as a file's name: without the characters Obsidian refuses or the leading dot of a hidden file."""
    return " ".join(UNSAFE_IN_NAMES.sub(" ", name).split()).lstrip(".")


def comparable(text: str) -> str:
    """`text` normalized for comparison, casefolded and in Unicode's normalization form C (NFC): like Obsidian, kulmine
    ignores the case of a name and the encoding of its accents."""
    return unicodedata.normalize("NFC", text).casefold()


def own_spelling(vault: Path, path: str) -> str:
    """`path` spelled as on the disk, so that a user who types `diary` reaches `Diary`; a name the disk lacks stays as
    typed."""
    spelled_names: list[str] = []
    for typed_name in path.strip("/").split("/"):
        try:
            names = os.listdir(vault.joinpath(*spelled_names))
        except OSError:
            names = []
        namesakes = [name for name in names if comparable(name) == comparable(typed_name)]
        spelled_names.append(typed_name if typed_name in namesakes or not namesakes else namesakes[0])
    return "/".join(spelled_names)


def note_index(vault: Path, every_folder: bool = False) -> dict[str, list[str]]:
    """The notes kulmine reads, by their `comparable` name without `.md`; with `every_folder`, also those in the folders
    it skips, as Obsidian sees them to resolve a link."""
    notes_by_name: dict[str, list[str]] = {}
    skipped = set() if every_folder else {Path(f).parts for f in excluded(vault)}
    for parent, children, files in os.walk(vault):
        relative = Path(parent).relative_to(vault)
        children[:] = [child for child in children
                       if not child.startswith(".") and (relative / child).parts not in skipped]
        for file in files:
            if file.endswith(".md") and (relative / file).parts not in skipped:
                notes_by_name.setdefault(comparable(file[:-3]), []).append(str(relative / file))
    return notes_by_name


def breadcrumb(vault: Path, note: str) -> list[str]:
    """The note's folders and name inside the vault, as Obsidian shows them, in Unicode's normalization form C (NFC):
    the vault's own name stays out, since a top folder can share it."""
    return list(Path(unicodedata.normalize("NFC", note)).with_suffix("").parts)


def shown_note(vault: Path, note: str, exists: bool) -> dict:
    """A note as a page shows it: one the vault lacks has a path and no content."""
    return {"path": note, "exists": exists, "breadcrumb": breadcrumb(vault, note),
            "content": (vault / note).read_text(encoding="utf-8", errors="replace") if exists else None,
            "url": obsidian_url(vault, note) if exists else None}


def from_folder(folder: str, target: str) -> str:
    """The path from the vault's root of a link target that starts with `./` or `../`, read from the linking note's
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


def new_note_path(vault: Path, target: str, linking_note: str) -> str:
    """Where Obsidian creates the note of a link that reaches none: at the link's own path, or for a bare name in the
    folder its `newFileLocation` setting gives new notes."""
    linking_folder = linking_note.rpartition("/")[0]
    names = [safe_name(name) for name in from_folder(linking_folder, target.strip().removesuffix(".md")).split("/")]
    if "/" not in target:
        settings = obsidian_settings(vault)
        folder = {"current": linking_folder, "folder": str(settings.get("newFileFolderPath") or "").strip("/")}.get(
            str(settings.get("newFileLocation")), "")
        names = [folder if folder in readable_folders(vault) else "", *names]
    return "/".join(name for name in names if name) + ".md"


def follow_link(vault: Path, target: str, linking_note: str) -> dict:
    """The note a link opens, or an empty one where Obsidian would create it. `refused` holds the reason when the link
    opens neither: it leads to a folder kulmine skips, or to a file that is no note."""
    if not target.strip():
        raise Invalid("the link names no note")
    note = link_destination(target, linking_note, note_index(vault, every_folder=True))
    name = target.strip().rpartition("/")[2]
    if note is None and Path(name).suffix and files_named(vault, name):
        return {"refused": f"{name} is a file, not a note: open it in Obsidian."}
    path = note or own_spelling(vault, new_note_path(vault, target, linking_note))
    for skipped in excluded(vault):
        if path == skipped:
            return {"refused": f"You excluded the note {Path(path).stem} from kulmine."}
        if path.startswith(skipped + "/"):
            return {"refused": f"{Path(path).stem} is in {skipped}, a folder you excluded from kulmine."}
    return shown_note(vault, path, note is not None)


def term_notes(vault: Path, terms: list[dict]) -> list[dict]:
    """For each term `{name, aliases, folder}`, the vault's note named like it or one of its aliases, or else the path
    a new note would get in `folder`. A new note is only proposed: `save_note` creates it."""
    notes_by_name = note_index(vault)
    vault_folders = readable_folders(vault)

    def notes_named(names: list[str]) -> list[str]:
        return [note for name in names for note in notes_by_name.get(comparable(name), [])]

    found = []
    for term in terms:
        name = str(term.get("name") or "").strip()
        folder = existing_folder(vault, str(term.get("folder") or ""), vault_folders)
        names = [name, *(str(alias).strip() for alias in term.get("aliases") or [])]
        # The note saved from a name lacks the characters Obsidian refuses in it.
        matches = notes_named(names) or notes_named([safe_name(name) for name in names])
        # A note inside the term's folder wins over a namesake elsewhere in the vault.
        matches.sort(key=lambda note: (not note.startswith(folder + "/") if folder else False, len(note)))
        note = matches[0] if matches else str(Path(folder) / (safe_name(name) + ".md"))
        found.append({"name": name, **shown_note(vault, note, bool(matches))})
    return found


def existing_folder(vault: Path, folder: str, vault_folders: list[str]) -> str:
    """The vault folder a term's `folder` names: the folder itself; else the longest vault folder its path ends with,
    which drops a leading vault name or a repeated path; else the one vault folder ending with its path. A folder the
    vault lacks stays as given, for a new topic; one outside the vault or in a folder kulmine skips becomes the vault's
    root."""
    folder = own_spelling(vault, folder.strip())
    if not folder or not inside(vault, vault / folder) or any(
            folder == skipped or folder.startswith(skipped + "/") for skipped in excluded(vault)):
        return ""
    folder_by_path = {comparable(vault_folder): vault_folder for vault_folder in vault_folders}
    names = comparable(folder).split("/")
    for start in range(len(names)):
        path_end = "/".join(names[start:])
        if path_end in folder_by_path:
            return folder_by_path[path_end]
    ending_folders = [vault_folder for path, vault_folder in folder_by_path.items() if path.endswith("/" + comparable(folder))]
    return ending_folders[0] if len(ending_folders) == 1 else folder


MIME_TYPE_BY_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml", ".bmp": "image/bmp", ".avif": "image/avif"}


def obsidian_settings(vault: Path) -> dict:
    """The settings the user changed in Obsidian for this vault; one left at its default is missing."""
    try:
        return json.loads((vault / ".obsidian" / "app.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def attachment_folder(vault: Path) -> str:
    """The folder Obsidian puts new attachments in, from its `attachmentFolderPath` setting; empty for the vault root
    or a folder relative to each note."""
    folder = str(obsidian_settings(vault).get("attachmentFolderPath") or "").strip().strip("/")
    return "" if folder.startswith(".") else folder


def files_named(vault: Path, name: str) -> list[Path]:
    """The vault's files called `name`, outside the hidden folders."""
    found = []
    for parent, children, files in os.walk(vault):
        children[:] = [child for child in children if not child.startswith(".")]
        found.extend(Path(parent) / file for file in files if comparable(file) == comparable(name))
    return found


def embed_file(vault: Path, note: str, target: str) -> Path | None:
    """The image file an embed `target` of `note` shows, found as Obsidian finds it: the path from the vault's root,
    from the note's folder, from the attachment folder, else the file with that name anywhere in the vault, the one
    under the note's folder first. None when no image inside the vault matches."""
    target = urllib.parse.unquote(target.split("#", 1)[0].split("|", 1)[0]).strip().lstrip("/")
    if not target or Path(target).suffix.casefold() not in MIME_TYPE_BY_SUFFIX:
        return None
    note_folder = Path(note).parent
    candidates = [vault / target, vault / note_folder / target]
    if attachment_folder(vault):
        candidates.append(vault / attachment_folder(vault) / target)
    for candidate in candidates:
        if inside(vault, candidate) and candidate.is_file():
            return candidate.resolve()
    # A file under the note's own folder wins, then the one nearest the vault's root.
    namesakes = sorted(files_named(vault, Path(target).name),
                       key=lambda file: (not file.parent.relative_to(vault).is_relative_to(note_folder),
                                         len(file.relative_to(vault).parts), str(file)))
    namesakes_inside_vault = [file for file in namesakes if inside(vault, file)]
    return namesakes_inside_vault[0].resolve() if namesakes_inside_vault else None


def inside(vault: Path, path: Path) -> bool:
    resolved = path.resolve()
    return resolved.is_relative_to(vault.resolve()) and not is_hidden(resolved.relative_to(vault.resolve()))


def save_note(vault: Path, note: str, content: str, base: str | None, moved_from: str = "") -> dict:
    """Write a note of the vault, creating its folders. `base` is the content the editor started from, None for a new
    note: when the file no longer matches it, someone changed the note meanwhile and nothing is written. `moved_from`
    is the note's old path when the user moved it to another folder: the note leaves it. Logs `learn` for a new note,
    `move` for a moved one and `revise` for a changed one."""
    target = vault / note
    for path in (note, moved_from) if moved_from else (note,):
        if Path(path).suffix != ".md" or not path or not inside(vault, vault / path):
            raise Invalid(f"{path} is not a note of the vault")
    moving = bool(moved_from) and moved_from != note
    source = vault / moved_from if moving else target
    current = source.read_text(encoding="utf-8", errors="replace") if source.exists() else None
    if moving and current is None:
        raise Changed(f"{moved_from} is no longer in the vault; reload the page")
    if (moving or base is None) and target.exists():
        raise Changed(f"{note} already exists in the vault; choose another folder or reload the page")
    if current != base:
        raise Changed("the note changed in the vault since this page loaded it; reload the page")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    if moving:
        source.unlink()
        append_log(vault, "move", note)
    if content != current:
        append_log(vault, "learn" if current is None else "revise", note)
    return {"path": note, "exists": True, "content": content, "url": obsidian_url(vault, note),
            "breadcrumb": breadcrumb(vault, note)}


# The log: one line a change, `## [2026-04-02] learn | Finance/Quant/Sharpe ratio`, newest last, so that
# `grep "^## \[" log.md | tail` shows the notes the user learned or revised lately.
LOG = Path(".kulmine") / "log.md"
LOG_ENTRY = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] ")


def append_log(vault: Path, operation: str, note: str, today: datetime.date | None = None) -> None:
    log_file = vault / LOG
    log_file.parent.mkdir(parents=True, exist_ok=True)
    entry = f"## [{(today or datetime.date.today()).isoformat()}] {operation} | {note.removesuffix('.md')}"
    # A note edited from a page is written at every pause in the typing: its revisions of one day make one line.
    if log_entries(vault, 1) == [entry]:
        return
    header = "" if log_file.exists() else "# Log\n\nThe changes the user made to the vault, newest last.\n\n"
    with log_file.open("a", encoding="utf-8") as log:
        log.write(f"{header}{entry}\n")


def log_entries(vault: Path, n_of_entries: int) -> list[str]:
    try:
        lines = (vault / LOG).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line for line in lines if LOG_ENTRY.match(line)][-n_of_entries:] if n_of_entries else []


# A frontmatter opens with a `key:` line: a note that opens with `---` and then text starts with a horizontal rule.
FRONTMATTER = re.compile(r"\A---\n([\w-]+:.*?)\n---\n?", re.S)
WORD = re.compile(r"[^\W_]+")
ACRONYM = re.compile(r"\b[A-Z]{2}\b")
# Words too common to tell one note from another, in the two languages the notes are written in.
STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how i if in into is it its me my no not of on or our so
that the their them then there these they this to was we what when where which who why will with you your
al alla alle allo agli che chi con come cosa da dal dalla dei del della delle di e gli ho il in la le lo ma mi
nel nella non per perché più quando quello questa questo se si sono su sul sulla tra un una uno voglio vorrei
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


def title_words(note: str) -> list[str]:
    """The words of the note's name and folders."""
    return words(" ".join(Path(note).with_suffix("").parts))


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


def frontmatter(text: str) -> dict[str, object]:
    """The note's frontmatter fields kulmine reads: `summary`, a string, and `aliases`, a list of strings, written
    inline (`aliases: [a, b]`) or as a YAML list. Other fields and other YAML forms are ignored."""
    match = FRONTMATTER.match(text)
    fields: dict[str, object] = {}
    if not match:
        return fields
    key = ""
    for line in match.group(1).splitlines():
        item = re.match(r"^\s+-\s*(.*)$", line)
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
        if skipping and re.match(r"^\s+-", line):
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


def note_words(vault: Path, note: str) -> list[str]:
    """The note's words, each repeated as often as its part of the note weighs (`FIELD_WEIGHTS`)."""
    text = (vault / note).read_text(encoding="utf-8", errors="replace")
    found = title_words(note) * FIELD_WEIGHTS["title"]
    for field, field_text in note_fields(text).items():
        found += words(field_text) * FIELD_WEIGHTS[field]
    return found


def summary(vault: Path, note: str) -> str:
    """The note's one-line summary from its frontmatter, or "" when it has none."""
    try:
        return str(frontmatter((vault / note).read_text(encoding="utf-8", errors="replace")).get("summary") or "")
    except OSError:
        return ""


def evaluate(vault: Path, cases: list[dict], n_of_notes: int = 5) -> dict:
    """How well `search` finds the expected notes of each case `{query, expected, kind}`: `recall` is the share of
    cases whose first expected note is among the first `n_of_notes` results (a case expecting none passes when search
    returns none), `mrr` the mean of 1/rank of that note. `misses` lists the failed cases with what search returned."""
    hits, reciprocal_ranks, misses = 0, [], []
    by_kind: dict[str, list[int]] = {}
    for case in cases:
        found = [match["path"] for match in search(vault, case["query"], n_of_notes)]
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
# Cosine similarities to the query, tuned for multilingual-e5-large on the test set of `vault.py eval`: a note found
# by meaning alone needs MIN_SIMILARITY, a note found by its words needs MIN_SIMILARITY_OF_WORD_MATCH, so a message
# on another subject that shares a few words with a note still finds nothing.
MIN_SIMILARITY = float(os.environ.get("KULMINE_MIN_SIMILARITY") or 0.85)
MIN_SIMILARITY_OF_WORD_MATCH = float(os.environ.get("KULMINE_MIN_SIMILARITY_OF_WORD_MATCH") or 0.83)
# The agent's notes are few and the hook lists them apart as weaker, so a note close in meaning across languages (an
# English lesson for an Italian message scores about 0.82) still comes back.
MIN_SIMILARITY_OF_AGENT_NOTE = float(os.environ.get("KULMINE_MIN_SIMILARITY_OF_AGENT_NOTE") or 0.8)
EVERY_NOTE = 1_000_000


def search(vault: Path, query: str, n_of_notes: int = 5, by_meaning: bool = True, agents: bool = False) -> list[dict]:
    """The notes of the vault that best match `query`, best first: the word ranking (`word_search`) fused with the
    ranking by meaning of the embedding server (`semantic.query`), when one runs, by reciprocal rank fusion, each
    gated by its similarity threshold. The notes the query names (`name_match`) come first, whatever their similarity: a
    word or a short question scores low against a whole note. With `agents`, the notes the agent added or changed on its own branch
    (`ai_copy.agent_notes`), ranked the same way among every note of that branch, each `path` relative to the AI
    copy."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    searched_folder, among = vault, None
    if agents:
        import ai_copy  # noqa: PLC0415

        try:
            among = ai_copy.agent_notes(vault)
        except ai_copy.Invalid:
            return []
        if not among:
            return []
        searched_folder = ai_copy.copy_path(vault)
    by_words = word_search(searched_folder, query, n_of_notes * 4, among)
    by_similarity = None
    if by_meaning and words(query):
        import semantic  # noqa: PLC0415

        by_similarity = semantic.query(vault, query, EVERY_NOTE, "ai" if agents else "vault")
        if by_similarity and among is not None:
            by_similarity = [match for match in by_similarity if match["path"] in among]
    if not by_similarity:
        return by_words[:n_of_notes]
    similarity_by_note = {match["path"]: match["similarity"] for match in by_similarity}
    min_similarity = MIN_SIMILARITY_OF_AGENT_NOTE if agents else MIN_SIMILARITY
    min_similarity_of_word_match = MIN_SIMILARITY_OF_AGENT_NOTE if agents else MIN_SIMILARITY_OF_WORD_MATCH
    close_notes = [match for match in by_similarity if match["similarity"] >= min_similarity][:n_of_notes * 4]
    name_match_by_note = {match["path"]: match["name_match"] for match in by_words}
    word_matches = [match for match in by_words if match["name_match"]
                    or similarity_by_note.get(match["path"], 0.0) >= min_similarity_of_word_match]
    fused_score_by_note: dict[str, float] = {}
    for ranking in (word_matches, close_notes):
        for rank, match in enumerate(ranking, 1):
            fused_score_by_note[match["path"]] = fused_score_by_note.get(match["path"], 0.0) + 1 / (RRF_K + rank)
    ranked_notes = sorted(fused_score_by_note,
                          key=lambda note: (-name_match_by_note.get(note, 0.0), -fused_score_by_note[note]))[:n_of_notes]
    return [{"path": note, "score": round(fused_score_by_note[note], 4), "name_match": name_match_by_note.get(note, 0.0)}
            for note in ranked_notes]


def name_words(text: str) -> set[str]:
    """The words that name a note: the text's search words and its two-letter acronyms ("DD")."""
    return {*words(text), *(acronym.lower() for acronym in ACRONYM.findall(text))}


def name_match(vault: Path, note: str, query: str) -> float:
    """How closely the query names the note, by its file's name or an alias: 1 for a whole name ("PCA"), the share of
    words in common for a short question on it ("spiegami la PCA") or a part of it ("sharpe" for "Sharpe ratio"), and 0
    when the name makes up less than half the query."""
    try:
        aliases = frontmatter((vault / note).read_text(encoding="utf-8", errors="replace")).get("aliases") or []
    except OSError:
        return 0.0
    query_words, spelled_query = name_words(query), WORD.findall(comparable(query))
    closest_match = 0.0
    for name in [Path(note).stem, *aliases]:  # type: ignore[misc]
        # A name too short for `name_words` ("k-NN") matches as a whole.
        if spelled_query and WORD.findall(comparable(name)) == spelled_query:
            return 1.0
        own_words = name_words(name)
        n_of_shared = len(own_words & query_words)
        if n_of_shared == min(len(own_words), len(query_words)) and 2 * n_of_shared >= len(query_words) > 0:
            closest_match = max(closest_match, n_of_shared / max(len(own_words), len(query_words)))
    return closest_match


def word_search(vault: Path, query: str, n_of_notes: int = 5, among: set[str] | None = None) -> list[dict]:
    """The notes of the vault that best match `query`, best first, ranked by BM25 (the standard full-text
    ranking): a query word counts more the rarer it is across the notes and the more often the note uses it, less in a
    long note. The notes the query names (`name_match`) come first. Any other note qualifies when its title holds a query
    word or its text holds two, and comes back when it scores at least half the best: a query that shares one stray word
    with a note's text finds nothing. With `among`, only those notes come back, against the best of them, while the
    rarity of each word still counts every note."""
    query_words = set(words(query))
    acronyms = name_words(query) - query_words
    vault_notes = notes(vault)
    if not query.strip() or not vault_notes:
        return []
    counts_by_note = {}
    for note in vault_notes:
        try:
            counts_by_note[note] = collections.Counter(note_words(vault, note))
        except OSError:
            continue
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
        # A note the query names holds at least half the query's words, so only a note with that many is read again.
        may_be_named = 2 * (len(matched_words) + len(acronyms)) >= len(query_words | acronyms)
        closeness = name_match(vault, note, query) if may_be_named else 0.0
        if closeness or len(matched_words) >= 2 or query_words & set(title_words(note)):
            scored_notes.append({"path": note, "score": round(score, 2), "words": sorted(matched_words), "name_match": closeness})
    scored_notes.sort(key=lambda match: (-match["name_match"], -match["score"]))
    best_score = max((match["score"] for match in scored_notes), default=0)
    return [match for match in scored_notes if match["name_match"]
            or match["score"] >= best_score * MIN_SHARE_OF_BEST][:n_of_notes]


CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
# Inside a table a link writes its pipe as `\|`.
WIKILINK = re.compile(r"!?\[\[([^\]|#^\\]+)(?:[#^][^\]|]*)?\\?(?:\|[^\]]*)?\]\]")
STUB_CHARS = 120
# A name or alias found in more notes than this is a common word ("todo", "range"), not a pointer to one note.
MAX_NOTES_NAMING = 5


def lint(vault: Path, folder: str = "", summaries: bool = True) -> dict:
    """The gaps the links, names and lengths of the notes of the vault, or of `folder`, show, outside the folders the
    lint skips: `unresolved` maps each link to a missing note (a concept the user named and never wrote down) to the
    notes that name it; `stubs` lists the notes with almost no text; `orphans` maps each note no other note links to,
    and that another note names in its text, to the notes that name it, where a link to it fits (an orphan nothing
    names has nowhere to be linked from, and the user finds it by its folder); `duplicate_names` maps a name several
    notes share and some link uses alone, which makes that link ambiguous, to those notes; `shared_aliases` maps an
    alias two notes claim, as an alias or as a file name, to those notes; `without_summary` the notes
    with no summary in their frontmatter, which the search ranks only by their words, left out with `summaries` off."""
    if folder and not (vault / folder).is_dir():
        raise Invalid(f"{folder} is not a folder of the vault")
    lint_skipped = [Path(f).parts for f in excluded(vault, LINT_SKIPPED)]

    def is_lint_skipped(note: str) -> bool:
        return any(Path(note).parts[:len(parts)] == parts for parts in lint_skipped)

    if folder and is_lint_skipped(folder + "/"):
        raise Invalid(f"{folder} is in the folders the lint skips: run `kulmine vault lint-include {folder}` first")
    linted_notes = [note for note in notes(vault, folder) if not is_lint_skipped(note)]
    notes_by_name = note_index(vault, every_folder=True)

    linked_notes: set[str] = set()
    bare_targets: set[str] = set()
    plain_texts: dict[str, str] = {}
    aliases_by_note: dict[str, list[str]] = {}
    for note in notes(vault):
        try:
            text = (vault / note).read_text(encoding="utf-8", errors="replace")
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
        # A file name several notes share (README, intro) is a folder's convention, not the name of one note.
        if len(notes_by_name.get(comparable(Path(orphan).stem), [])) == 1:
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
        text = (vault / note).read_text(encoding="utf-8", errors="replace")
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
        for name in {comparable(name) for name in (Path(note).stem, *aliases)}:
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
            "duplicate_names": {Path(paths[0]).stem: sorted(paths) for name, paths in sorted(note_index(vault).items())
                                if len(paths) > 1 and name in bare_targets
                                and any(path in linted_notes for path in paths)},
            "shared_aliases": shared_aliases,
            **({"without_summary": sorted(without_summary)} if summaries else {})}


def snapshot() -> dict:
    vault = connected()
    if vault is None:
        return {"vault": None, "obsidian_vaults": obsidian_vaults()}
    return {"vault": str(vault), "name": vault.name, "excluded": excluded(vault),
            "lint_skipped": excluded(vault, LINT_SKIPPED), "n_of_notes": len(notes(vault)), "folders": folders(vault)}


def pick(known_vaults: list[str]) -> str:
    """Ask in the terminal which of Obsidian's vaults to connect; "" when there is none to pick or no terminal."""
    if not known_vaults:
        print("Obsidian has opened no vault on this computer: run `kulmine vault connect PATH`.", file=sys.stderr)
        return ""
    for number, known in enumerate(known_vaults, 1):
        print(f"{number}. {Path(known).name}  ({known})")
    if not sys.stdin.isatty():
        print("Run `kulmine vault connect PATH` with one of these paths.", file=sys.stderr)
        return ""
    try:
        answer = input(f"Vault to connect [1-{len(known_vaults)}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        answer = ""
        print()
    if not answer:
        print("No vault connected.", file=sys.stderr)
        return ""
    if not answer.isdigit() or not 1 <= int(answer) <= len(known_vaults):
        print(f"{answer} is not one of the numbers above.", file=sys.stderr)
        return ""
    return known_vaults[int(answer) - 1]


def ai_command(vault: Path, options: argparse.Namespace) -> int:
    """Run a `vault ai` command; prints its JSON, a diff or the AI copy's folder."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ai_copy  # noqa: PLC0415

    try:
        if options.ai_command == "path":
            print(ai_copy.open_copy(vault)["copy"])
            return 0
        if options.ai_command == "sync":
            ai_copy.ensure_copy(vault)
            ai_copy.sync(vault, first_push=True)
            print(f"The agent's branch `{ai_copy.AI_BRANCH}` is the same here and on GitHub.")
            return 0
        if options.ai_command == "diff" and options.file:
            print(ai_copy.patch(vault, options.branch, options.file, options.commit), end="")
            return 0
        if options.ai_command == "diff":
            ai_status: object = ai_copy.changed_files(vault, options.branch, options.commit)
        elif options.ai_command == "merge":
            ai_status = ai_copy.merge(vault, options.branch, options.commit)
        elif options.ai_command == "revert":
            ai_status = ai_copy.revert(vault, options.commit)
        else:
            ai_status = ai_copy.status(vault)
    except ai_copy.Invalid as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(ai_status, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine vault", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", metavar="{show,connect,notes,search,log,lint,exclude,include,lint-skip,lint-include,eval,ai}")
    commands.add_parser("show", help="print the connected vault, the folders kulmine and the lint skip and the number of notes as "
                                     "JSON (default)")
    connecting = commands.add_parser("connect", help="connect the Obsidian vault at PATH")
    connecting.add_argument("path", nargs="?", help="the vault's folder (default: pick one of the vaults Obsidian knows)")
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
                                                           "vault")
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
                                                  "(default: .kulmine/search-eval.json in the vault)")
    evaluating.add_argument("cases", nargs="?", default="")
    ai_parser = commands.add_parser("ai", help="the agent's own branch of the vault, in the AI copy (`ai -h`)")
    ai_commands = ai_parser.add_subparsers(dest="ai_command", metavar="{status,path,sync,diff,merge,revert}")
    ai_commands.add_parser("status", help="print the AI copy, the agent's branch with the commits your vault lacks and "
                                          "the latest copied into it as JSON (default)")
    ai_commands.add_parser("path", help="bring your latest notes into the agent's branch and print the AI copy's "
                                        "folder, where the agent writes")
    ai_commands.add_parser("sync", help="send the agent's commits to the vault's GitHub repository and bring in the "
                                        "ones made on another computer or in a cloud session")
    ai_diff_parser = ai_commands.add_parser("diff", help="print the notes BRANCH changes, or one note's diff with --file")
    ai_diff_parser.add_argument("branch")
    ai_diff_parser.add_argument("--commit", default="", help="only this commit of the branch")
    ai_diff_parser.add_argument("--file", default="", help="print this note's diff")
    ai_merge_parser = ai_commands.add_parser("merge", help="copy the COMMITs of BRANCH into the vault")
    ai_merge_parser.add_argument("branch")
    ai_merge_parser.add_argument("commit", nargs="+")
    ai_revert_parser = ai_commands.add_parser("revert", help="undo COMMIT, an AI change already copied into the vault")
    ai_revert_parser.add_argument("commit")
    options = parser.parse_args(argv)
    try:
        if options.command == "connect":
            path = options.path or pick(obsidian_vaults())
            if not path:
                return 1
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import ai_copy  # noqa: PLC0415
            import cloud_vault  # noqa: PLC0415

            if not cloud_vault.is_cloud_session():
                print(f"Connected the vault {connect(path)}")
                return 0
            try:
                folder = cloud_vault.connect(Path(path).expanduser().resolve())
                print(f"Connected the vault {folder}")
                ai_copy.sync(folder)
            except (ai_copy.Invalid, cloud_vault.vault.Invalid) as error:
                raise Invalid(str(error)) from error
            return 0
        vault = connected()
        if vault is None:
            print("No Obsidian vault connected: run `kulmine vault connect PATH`.", file=sys.stderr)
            return 1
        if options.command == "ai":
            return ai_command(vault, options)
        if options.command == "search":
            import ai_copy  # noqa: PLC0415

            searched_folder = ai_copy.copy_path(vault) if options.agents else vault
            for match in search(vault, " ".join(options.query), options.n, agents=options.agents):
                print(searched_folder / match["path"])
            return 0
        if options.command == "log":
            if options.n < 1:
                print("-n takes a number of 1 or more.", file=sys.stderr)
                return 1
            entries = log_entries(vault, options.n)
            print("\n".join(entries) if entries else f"No change logged yet in {vault / LOG}.")
            return 0
        if options.command == "eval":
            cases_file = Path(options.cases) if options.cases else vault / EVAL
            cases = json.loads(cases_file.read_text(encoding="utf-8"))
            print(json.dumps(evaluate(vault, cases), ensure_ascii=False, indent=2))
            return 0
        if options.command == "lint":
            linted_vault = vault
            if options.ai:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import ai_copy  # noqa: PLC0415

                linted_vault = ai_copy.copy_path(vault)
                if not (linted_vault / ".git").exists():
                    raise Invalid("the agent's branch has no AI copy yet: run `kulmine vault ai path` first")
            print(json.dumps(lint(linted_vault, own_spelling(linted_vault, options.folder), summaries=not options.ai),
                             ensure_ascii=False, indent=2))
            return 0
        if options.command == "notes":
            folder = own_spelling(vault, options.folder)
            if folder and not (vault / folder).is_dir():
                raise Invalid(f"{folder} is not a folder of the vault")
            for note in notes(vault, folder):
                print(vault / note)
            return 0
        if options.command in ("exclude", "include"):
            asked = {own_spelling(vault, folder) for folder in options.folder}
            current = set(excluded(vault))
            save_excluded(vault, sorted(current | asked if options.command == "exclude" else current - asked))
        if options.command in ("lint-skip", "lint-include"):
            asked = {own_spelling(vault, folder) for folder in options.folder}
            current = set(excluded(vault, LINT_SKIPPED))
            save_excluded(vault, sorted(current | asked if options.command == "lint-skip" else current - asked),
                          LINT_SKIPPED)
            print(json.dumps({"lint_skipped": excluded(vault, LINT_SKIPPED)}, ensure_ascii=False, indent=2))
            return 0
        snapshot_now = snapshot()
        print(json.dumps({key: snapshot_now[key] for key in ("vault", "excluded", "lint_skipped", "n_of_notes")}, ensure_ascii=False,
                         indent=2))
        return 0
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
