#!/usr/bin/env python3
"""Connect the user's Obsidian vault to kulmine and keep its roles.

`vault.py` prints the connected vault and its roles as JSON; `vault.py connect [PATH]` connects the vault at PATH, or
asks which of the vaults Obsidian knows to connect; `vault.py notes ROLE` prints the path of every note of a role, one
per line; `vault.py search QUERY` the notes that best match QUERY, the ones the agent reads; `vault.py log` the
notes saved last from kulmine's pages; `vault.py lint ROLE` what the links between the notes show about a role's notes.

The vault is the user's, not a project's: its path is kept in `$KULMINE_CONFIG_HOME/config.json`, by default
`${XDG_CONFIG_HOME:-~/.config}/kulmine/config.json`. Connecting creates `.kulmine/roles/` inside the vault; each role
(a quant, a UI/UX designer, a doctor) is one JSON file there, `{"name": "Quant", "folders": ["Finance/Quant"]}`, whose
folders hold the notes of that role. Standard library only, Python 3.9 or later.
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
import urllib.parse
from pathlib import Path

CONFIG = Path(os.environ.get("KULMINE_CONFIG_HOME")
              or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kulmine") / "config.json"
ROLES = Path(".kulmine") / "roles"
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
    (vault / ROLES).mkdir(parents=True, exist_ok=True)
    config = read_config()
    config["vault"] = str(vault)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return vault


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def is_hidden(relative: Path) -> bool:
    return any(part.startswith(".") for part in relative.parts)


def folders(vault: Path) -> list[str]:
    """Every folder of the vault outside the hidden ones (`.obsidian`, `.kulmine`, `.trash`)."""
    found = []
    for parent, children, _ in os.walk(vault):
        children[:] = sorted(child for child in children if not child.startswith("."))
        found.extend(str((Path(parent) / child).relative_to(vault)) for child in children)
    return found


def notes(vault: Path, role_folders: list[str]) -> list[str]:
    found: set[str] = set()
    for folder in role_folders:
        for note in (vault / folder).rglob("*.md"):
            relative = note.relative_to(vault)
            if not is_hidden(relative):
                found.add(str(relative))
    return sorted(found)


def obsidian_url(vault: Path, note: str) -> str:
    query = urllib.parse.urlencode({"vault": vault.name, "file": note.removesuffix(".md")}, quote_via=urllib.parse.quote)
    return f"obsidian://open?{query}"


def roles(vault: Path) -> list[dict]:
    found = []
    for role_file in sorted((vault / ROLES).glob("*.json")):
        try:
            role = json.loads(role_file.read_text(encoding="utf-8"))
        except ValueError:
            continue
        role_folders = [f for f in role.get("folders", []) if (vault / f).is_dir()]
        found.append({"slug": role_file.stem, "name": role.get("name") or role_file.stem, "folders": role_folders,
                      "notes": notes(vault, role_folders)})
    return found


def find_role(vault: Path, name: str) -> dict:
    role = next((r for r in roles(vault) if name in (r["slug"], r["name"]) or slug(name) == r["slug"]), None)
    if role is None:
        raise Invalid(f"no role {name!r} in {vault / ROLES}")
    return role


def save_role(vault: Path, name: str, role_folders: list[str], old_slug: str = "") -> None:
    name = name.strip()
    if not slug(name):
        raise Invalid("a role needs a name")
    for folder in role_folders:
        target = (vault / folder).resolve()
        if not target.is_dir() or not target.is_relative_to(vault):
            raise Invalid(f"{folder} is not a folder of the vault")
    if old_slug and old_slug != slug(name):
        (vault / ROLES / f"{old_slug}.json").unlink(missing_ok=True)
    (vault / ROLES).mkdir(parents=True, exist_ok=True)
    role_file = vault / ROLES / f"{slug(name)}.json"
    role_file.write_text(json.dumps({"name": name, "folders": role_folders}, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")


def delete_role(vault: Path, role_slug: str) -> None:
    (vault / ROLES / f"{slug(role_slug)}.json").unlink(missing_ok=True)


UNSAFE_IN_NAMES = re.compile(r'[\\/:*?"<>|#^\[\]]')


def note_index(vault: Path) -> dict[str, list[str]]:
    """Every note of the vault outside the hidden folders, by its lowercased name without `.md`."""
    notes_by_name: dict[str, list[str]] = {}
    for parent, children, files in os.walk(vault):
        children[:] = [child for child in children if not child.startswith(".")]
        for file in files:
            if file.endswith(".md"):
                note = str((Path(parent) / file).relative_to(vault))
                notes_by_name.setdefault(file[:-3].casefold(), []).append(note)
    return notes_by_name


def breadcrumb(vault: Path, note: str) -> list[str]:
    """The note's folders and name inside the vault, as Obsidian shows them: the vault's own name stays out, since a
    top folder can share it."""
    return list(Path(note).with_suffix("").parts)


def term_notes(vault: Path, terms: list[dict]) -> list[dict]:
    """For each term `{name, aliases, folder}`, the vault's note named like it or one of its aliases, or else the path
    a new note would get in `folder`. A new note is only proposed: `save_note` creates it."""
    notes_by_name = note_index(vault)
    vault_folders = folders(vault)
    found = []
    for term in terms:
        name = str(term.get("name") or "").strip()
        folder = existing_folder(vault, str(term.get("folder") or ""), vault_folders)
        matches = [note for candidate in [name, *(term.get("aliases") or [])]
                   for note in notes_by_name.get(str(candidate).strip().casefold(), [])]
        # A note inside the term's folder wins over a namesake elsewhere in the vault.
        matches.sort(key=lambda note: (not note.startswith(folder + "/") if folder else False, len(note)))
        if matches:
            note = matches[0]
            content = (vault / note).read_text(encoding="utf-8", errors="replace")
            found.append({"name": name, "path": note, "exists": True, "content": content,
                          "url": obsidian_url(vault, note), "breadcrumb": breadcrumb(vault, note)})
        else:
            note = str(Path(folder) / (UNSAFE_IN_NAMES.sub(" ", name).strip() + ".md"))
            found.append({"name": name, "path": note, "exists": False, "content": None,
                          "url": None, "breadcrumb": breadcrumb(vault, note)})
    return found


def existing_folder(vault: Path, folder: str, vault_folders: list[str]) -> str:
    """The vault folder a term's `folder` names: the folder itself; else the longest vault folder its path ends with,
    which drops a leading vault name or a repeated path; else the one vault folder ending with its path. A folder the
    vault lacks stays as given, for a new topic; one outside the vault becomes the vault's root."""
    folder = folder.strip().strip("/")
    if not folder or not inside(vault, vault / folder):
        return ""
    if folder in vault_folders:
        return folder
    parts = Path(folder).parts
    for start in range(1, len(parts)):
        path_end = str(Path(*parts[start:]))
        if path_end in vault_folders:
            return path_end
    ending_folders = [vault_folder for vault_folder in vault_folders if vault_folder.endswith("/" + folder)]
    return ending_folders[0] if len(ending_folders) == 1 else folder


MIME_TYPE_BY_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml", ".bmp": "image/bmp", ".avif": "image/avif"}


def attachment_folder(vault: Path) -> str:
    """The folder Obsidian puts new attachments in, from its `attachmentFolderPath` setting; empty for the vault root
    or a folder relative to each note."""
    try:
        settings = json.loads((vault / ".obsidian" / "app.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    folder = str(settings.get("attachmentFolderPath") or "").strip().strip("/")
    return "" if folder.startswith(".") else folder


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
    target_name_folded = Path(target).name.casefold()
    namesakes = []
    for parent, children, files in os.walk(vault):
        children[:] = [child for child in children if not child.startswith(".")]
        namesakes.extend(Path(parent) / file for file in files if file.casefold() == target_name_folded)
    # A file under the note's own folder wins, then the one nearest the vault's root.
    namesakes.sort(key=lambda file: (not file.parent.relative_to(vault).is_relative_to(note_folder),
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
    header = "" if log_file.exists() else "# Log\n\nThe changes the user made to the vault, newest last.\n\n"
    with log_file.open("a", encoding="utf-8") as log:
        log.write(f"{header}## [{(today or datetime.date.today()).isoformat()}] {operation} | {note.removesuffix('.md')}\n")


def log_entries(vault: Path, n_of_entries: int) -> list[str]:
    try:
        lines = (vault / LOG).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line for line in lines if LOG_ENTRY.match(line)][-n_of_entries:] if n_of_entries else []


FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
WORD = re.compile(r"[^\W_]+")
# Words too common to tell one note from another, in the two languages the notes are written in.
STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how i if in into is it its me my no not of on or our so
that the their them then there these they this to was we what when where which who why will with you your
al alla alle allo agli che chi con come cosa da dal dalla dei del della delle di e gli ho il in la le lo ma mi
nel nella non per perché più quando quello questa questo se si sono su sul sulla tra un una uno voglio vorrei
anche ancora avere essere fare usare posso devo dove ogni solo tutto tutti così
""".split())
TITLE_WEIGHT = 3
BM25_K1 = 1.2
BM25_B = 0.75
# A match below this share of the best score is about something else.
MIN_SHARE_OF_BEST = 0.5


def words(text: str) -> list[str]:
    """The text's words for search: lowercased, at least three letters long, stopwords out."""
    return [word for word in WORD.findall(text.casefold()) if len(word) >= 3 and word not in STOPWORDS]


def title_words(note: str) -> list[str]:
    """The words of the note's name and folders."""
    return words(" ".join(Path(note).with_suffix("").parts))


def note_words(vault: Path, note: str) -> list[str]:
    """The note's words, its title counted `TITLE_WEIGHT` times: a note is about the words in its title."""
    text = (vault / note).read_text(encoding="utf-8", errors="replace")
    return title_words(note) * TITLE_WEIGHT + words(FRONTMATTER.sub("", text))


def search(vault: Path, query: str, n_of_notes: int = 5) -> list[dict]:
    """The notes of the vault's roles that best match `query`, best first, ranked by BM25 (the standard full-text
    ranking): a query word counts more the rarer it is across the notes and the more often the note uses it, less in a
    long note. A note qualifies when its title holds a query word or its text holds two, and comes back when it scores
    at least half the best: a query that shares one stray word with a note's text finds nothing."""
    query_words = set(words(query))
    role_notes = sorted({note for role in roles(vault) for note in role["notes"]})
    if not query_words or not role_notes:
        return []
    counts_by_note = {}
    for note in role_notes:
        try:
            counts_by_note[note] = collections.Counter(note_words(vault, note))
        except OSError:
            continue
    n_of_documents = len(counts_by_note)
    average_length = sum(sum(counts.values()) for counts in counts_by_note.values()) / max(n_of_documents, 1) or 1
    n_of_notes_by_word = {word: sum(1 for counts in counts_by_note.values() if word in counts) for word in query_words}
    scored_notes = []
    for note, counts in counts_by_note.items():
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
        if len(matched_words) >= 2 or query_words & set(title_words(note)):
            scored_notes.append({"path": note, "score": round(score, 2), "words": sorted(matched_words)})
    scored_notes.sort(key=lambda match: -match["score"])
    best_score = scored_notes[0]["score"] if scored_notes else 0
    return [match for match in scored_notes if match["score"] >= best_score * MIN_SHARE_OF_BEST][:n_of_notes]


CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
WIKILINK = re.compile(r"!?\[\[([^\]|#^]+)(?:[#^][^\]|]*)?(?:\|[^\]]*)?\]\]")
STUB_CHARS = 120


def lint(vault: Path, role_name: str) -> dict:
    """The gaps the links and lengths of a role's notes show: `unresolved` maps each link to a missing note (a concept
    the user named and never wrote down) to the notes that name it; `stubs` lists the notes with almost no text."""
    role = find_role(vault, role_name)
    notes_by_name = note_index(vault)

    every_note = sorted(note for notes in notes_by_name.values() for note in notes)

    def resolve(target: str, linking_note: str) -> str | None:
        """The note a link reaches, as Obsidian finds it: by name, by a path from the vault's root or the end of
        one, or by a path relative to the linking note (`./`, `../`); case never matters."""
        target = target.strip().removesuffix(".md")
        if "/" not in target:
            matches = notes_by_name.get(target.casefold(), [])
            return min(matches, key=len) if matches else None
        if target.startswith(("./", "../")):
            target = os.path.normpath(Path(linking_note).parent / target)
        path = f"{target}.md".casefold()
        return next((note for note in every_note if note.casefold() == path or note.casefold().endswith("/" + path)),
                    None)

    unresolved: dict[str, list[str]] = {}
    # Obsidian resolves a link whatever its case, so one missing note keeps the first spelling met.
    spellings: dict[str, str] = {}
    stubs = []
    for note in role["notes"]:
        text = (vault / note).read_text(encoding="utf-8", errors="replace")
        for target in WIKILINK.findall(CODE.sub("", text)):
            if Path(target).suffix not in ("", ".md") or resolve(target, note) is not None:
                continue
            spelling = spellings.setdefault(target.strip().casefold(), target.strip())
            naming_notes = unresolved.setdefault(spelling, [])
            if note not in naming_notes:
                naming_notes.append(note)
        if len(re.sub(r"(?m)^#+ .*$|\s", "", FRONTMATTER.sub("", text))) < STUB_CHARS:
            stubs.append(note)
    return {"role": role["name"], "n_of_notes": len(role["notes"]),
            "unresolved": dict(sorted(unresolved.items(), key=lambda pair: (-len(pair[1]), pair[0].casefold()))),
            "stubs": sorted(stubs)}


def snapshot() -> dict:
    vault = connected()
    if vault is None:
        return {"vault": None, "obsidian_vaults": obsidian_vaults()}
    found_roles = roles(vault)
    for role in found_roles:
        role["notes"] = [{"path": note, "url": obsidian_url(vault, note)} for note in role["notes"]]
    return {"vault": str(vault), "name": vault.name, "roles": found_roles, "folders": folders(vault)}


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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine vault", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", metavar="{show,connect,notes,search,log,lint}")
    commands.add_parser("show", help="print the connected vault and its roles as JSON (default)")
    connecting = commands.add_parser("connect", help="connect the Obsidian vault at PATH")
    connecting.add_argument("path", nargs="?", help="the vault's folder (default: pick one of the vaults Obsidian knows)")
    listing = commands.add_parser("notes", help="print the path of every note of ROLE, one per line")
    listing.add_argument("role")
    searching = commands.add_parser("search", help="print the paths of the notes that best match QUERY, best first")
    searching.add_argument("query", nargs="+")
    searching.add_argument("-n", type=int, default=5, help="at most how many (default 5)")
    logging = commands.add_parser("log", help="print the latest notes saved from kulmine's pages, newest last")
    logging.add_argument("-n", type=int, default=20, help="how many, at least 1 (default 20)")
    linting = commands.add_parser("lint", help="print ROLE's links to missing notes and its stubs as JSON")
    linting.add_argument("role")
    options = parser.parse_args(argv)
    try:
        if options.command == "connect":
            path = options.path or pick(obsidian_vaults())
            if not path:
                return 1
            print(f"Connected the vault {connect(path)}")
            return 0
        vault = connected()
        if vault is None:
            print("No Obsidian vault connected: run `kulmine vault connect PATH`.", file=sys.stderr)
            return 1
        if options.command == "search":
            for match in search(vault, " ".join(options.query), options.n):
                print(vault / match["path"])
            return 0
        if options.command == "log":
            if options.n < 1:
                print("-n takes a number of 1 or more.", file=sys.stderr)
                return 1
            entries = log_entries(vault, options.n)
            print("\n".join(entries) if entries else f"No change logged yet in {vault / LOG}.")
            return 0
        if options.command == "lint":
            print(json.dumps(lint(vault, options.role), ensure_ascii=False, indent=2))
            return 0
        if options.command == "notes":
            for note in find_role(vault, options.role)["notes"]:
                print(vault / note)
            return 0
        print(json.dumps({"vault": str(vault), "roles": [{"name": r["name"], "folders": r["folders"],
                                                          "n_of_notes": len(r["notes"])} for r in roles(vault)]},
                         ensure_ascii=False, indent=2))
        return 0
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
