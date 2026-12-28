#!/usr/bin/env python3
"""The projects the user moves between in the sidebar of kulmine's app (`projects.js`).

    projects.py [list]        print the folder of each project, one per line
    projects.py add PATH      add the project of the git repository around PATH and print its folder
    projects.py remove PATH   take the project out of the sidebar; its files and its pages stay where they are

A project is the main folder of a git repository: its worktrees belong to it. A project joins the sidebar by itself the
first time the app opens on it, and one the user removed comes back only when the user adds it again. The list is in
`projects.json`, in the app's own folder, beside the checkouts whose pages the KB (knowledge base) screen lists.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for directory in (HERE, HERE.parent / "hooks"):
    sys.path.insert(0, str(directory))
import page_data  # noqa: E402
import repository  # noqa: E402

PROJECTS_FILE = "projects.json"


class Invalid(ValueError):
    pass


def project_of(root: Path) -> Path:
    """The project of a checkout: the main folder of its repository, or the folder itself outside git."""
    return repository.main_checkout(str(root)) or root


def by_name(project: Path) -> tuple[str, str]:
    return project.name.casefold(), str(project)


def removed() -> set[str]:
    return set(page_data.stored_json(PROJECTS_FILE).get("removed") or [])


def save_removed(projects: set[str]) -> None:
    page_data.store_json(PROJECTS_FILE, {**page_data.stored_json(PROJECTS_FILE), "removed": sorted(projects)})


def listed() -> list[Path]:
    """The projects of the sidebar, by name. A project whose folder is out of reach, as on an unplugged disk, comes back
    with the folder."""
    roots = [Path(root) for root in page_data.stored_json(PROJECTS_FILE).get("roots") or []]
    projects = {project_of(root) for root in roots if root.is_dir()}
    hidden = removed()
    return sorted((project for project in projects if str(project) not in hidden), key=by_name)


def remember(root: Path) -> None:
    """Note a checkout the app opened, and its project. The project outlives the worktree."""
    page_data.remember_project(root)
    page_data.remember_project(project_of(root))


def add(path: str) -> Path:
    """Add the project around `path`, a folder the user chose or typed."""
    typed = path.strip()
    folder = Path(typed).expanduser()
    if not typed or not folder.is_dir():
        raise Invalid(f"There is no folder at {typed}" if typed else "The path is empty")
    project = project_of(folder.resolve())
    # A folder outside git is a project only once the app was opened on it: the user may bring it back after removing it.
    if repository.checkout(str(folder)) is None and str(project) not in removed():
        raise Invalid(f"{folder} is not in a git repository")
    page_data.remember_project(project)
    save_removed(removed() - {str(project)})
    return project


def remove(project: Path) -> None:
    if project not in listed():
        raise Invalid(f"{project} is not among the projects")
    save_removed(removed() | {str(project)})


def snapshot(root: Path) -> dict:
    """The sidebar's projects while the checkout `root` is open. The open project is always there, removed or not."""
    current = project_of(root)
    projects = sorted({*listed(), current}, key=by_name)
    return {"current": str(current), "projects": [{"root": str(project), "name": project.name} for project in projects]}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine projects", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("list", help="print the folder of each project (default)")
    commands.add_parser("add", help="add the project around PATH").add_argument("path")
    commands.add_parser("remove", help="take the project out of the sidebar").add_argument("path")
    options = parser.parse_args(argv)
    try:
        if options.command == "add":
            print(add(options.path))
        elif options.command == "remove":
            remove(project_of(Path(options.path).expanduser().resolve()))
        else:
            for project in listed():
                print(project)
    except Invalid as error:
        print(f"kulmine: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
