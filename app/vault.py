#!/usr/bin/env python3
"""Connect the user's Obsidian vault to kulmine and keep its roles.

`vault.py` prints the connected vault and its roles as JSON; `vault.py connect [PATH]` connects the vault at PATH, or
asks which of the vaults Obsidian knows to connect; `vault.py notes ROLE` prints the path of every note of a role, one
per line.

The vault is the user's, not a project's: its path is kept in `$KULMINE_CONFIG_HOME/config.json`, by default
`${XDG_CONFIG_HOME:-~/.config}/kulmine/config.json`. Connecting creates `.kulmine/roles/` inside the vault; each role
(a quant, a UI/UX designer, a doctor) is one JSON file there, `{"name": "Quant", "folders": ["Finance/Quant"]}`, whose
folders hold the notes of that role. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import json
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
    return [vault.name, *Path(note).with_suffix("").parts]


def term_notes(vault: Path, terms: list[dict]) -> list[dict]:
    """For each term `{name, aliases, folder}`, the vault's note named like it or one of its aliases, or else the path
    a new note would get in `folder`. A new note is only proposed: `save_note` creates it."""
    notes_by_name = note_index(vault)
    found = []
    for term in terms:
        name = str(term.get("name") or "").strip()
        folder = str(term.get("folder") or "").strip("/")
        if folder and not inside(vault, vault / folder):
            folder = ""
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


def inside(vault: Path, path: Path) -> bool:
    resolved = path.resolve()
    return resolved.is_relative_to(vault.resolve()) and not is_hidden(resolved.relative_to(vault.resolve()))


def save_note(vault: Path, note: str, content: str, base: str | None) -> dict:
    """Write a note of the vault. `base` is the content the editor started from, None for a new note: when the file
    no longer matches it, someone changed the note meanwhile and nothing is written."""
    target = vault / note
    if target.suffix != ".md" or not note or not inside(vault, target):
        raise Invalid(f"{note} is not a note of the vault")
    current = target.read_text(encoding="utf-8", errors="replace") if target.exists() else None
    if current != base:
        raise Changed("the note changed in the vault since this page loaded it; reload the page")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"path": note, "exists": True, "content": content, "url": obsidian_url(vault, note),
            "breadcrumb": breadcrumb(vault, note)}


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
    commands = parser.add_subparsers(dest="command", metavar="{show,connect,notes}")
    commands.add_parser("show", help="print the connected vault and its roles as JSON (default)")
    connecting = commands.add_parser("connect", help="connect the Obsidian vault at PATH")
    connecting.add_argument("path", nargs="?", help="the vault's folder (default: pick one of the vaults Obsidian knows)")
    listing = commands.add_parser("notes", help="print the path of every note of ROLE, one per line")
    listing.add_argument("role")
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
