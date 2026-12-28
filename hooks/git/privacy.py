#!/usr/bin/env python3
"""`kulmine privacy`: the user's side of the check for personal data in pushes (`check_push.py`).

`check [REVISION...]` looks for personal data in commits, by default the ones no remote has; `words` prints the user's list of
private words, and `words add`, `words remove` and `words suggest` change it; `allow CODE...` lets a match through in this
repository, from the user's own terminal only; `install` adds the check to this repository's `pre-push` hook, and removes a
`core.hooksPath` that names a missing folder, since git runs no hook under it.

`words suggest` proposes the names this computer knows: the repositories where the user opened Claude Code that are private or
have no remote, the folders inside them where a session started, the private repositories of their GitHub account, and the
user name of a private email address. A common or short word comes switched off, since it would stop harmless pushes, and so
does a name the user left out or removed before.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_push import (ALLOWED, Failed, counted, git, git_setting, is_public, places_by_match,  # noqa: E402
                        report, texts_of, web_address)
from install_push_check import Obstacle,forget_missing_folders, install  # noqa: E402
from personal_data import (MIN_WORD_CHARS, WORDS_FILE, PersonalData, UnfindableName, change_words,  # noqa: E402
                           declined_words, fault_of, is_private, private_words, typed_name, without_marks)
from repository import checkout, main_checkout  # noqa: E402

CLAUDE_CONFIGURATION_FILES = (Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json",
                              Path.home() / ".claude.json")
DICTIONARY = Path("/usr/share/dict/words")
# Folder names every project uses, beside the words of the dictionary.
COMMON_NAMES = frozenset("""
api app apps backend cli code demo docs dotfiles frontend lib main notes packages repo scripts server site src stats test tests
web website
""".split())


class Suggestion(NamedTuple):
    word: str
    origin: str
    is_ambiguous: bool
    is_declined: bool = False

    @property
    def is_ticked(self) -> bool:
        """Whether the name comes switched on."""
        return not (self.is_ambiguous or self.is_declined)

    @property
    def note(self) -> str:
        """The origin of the name, with the reason it comes switched off."""
        reason = "A common or short word: it would stop many pushes." if self.is_ambiguous else "You left it out." if self.is_declined else ""
        return f"{self.origin}. {reason}" if reason else self.origin


# The suggestions

def opened_folders() -> list[Path]:
    """The folders where the user opened Claude Code, by its own configuration."""
    for file in CLAUDE_CONFIGURATION_FILES:
        try:
            projects = json.loads(file.read_text(encoding="utf-8"))["projects"]
        except (OSError, ValueError, KeyError):
            continue
        return [Path(folder) for folder in projects if Path(folder).is_dir()]
    return []


def remote_addresses(root: Path) -> list[str]:
    remote_config = subprocess.run(["git", "-C", str(root), "config", "--get-regexp", r"^remote\..*\.url$"],
                                   capture_output=True, encoding="utf-8", errors="replace")
    return [address for line in remote_config.stdout.splitlines() if (address := web_address(line.partition(" ")[2]))]


def is_published(root: Path) -> bool:
    """Whether anyone can read the repository on one of its remotes. A host without an answer leaves it private: the user
    confirms each suggestion."""
    return any(is_public(address) for address in remote_addresses(root))


def private_project_names() -> dict[str, str]:
    """The origin of each name: the private repositories the user worked in, and the folders inside them."""
    folders_by_root: dict[Path, list[Path]] = {}
    for folder in opened_folders():
        root = main_checkout(str(folder))
        if root:
            folders_by_root.setdefault(root, []).append(folder.resolve())
    with ThreadPoolExecutor(max_workers=8) as pool:
        is_published_by_root = dict(zip(folders_by_root, pool.map(is_published, folders_by_root)))
    origin_by_name = {}
    for root, folders in folders_by_root.items():
        if is_published_by_root[root]:
            continue
        names = [root.name, *(re.sub(r"\.git/?$", "", address).rpartition("/")[2] for address in remote_addresses(root))]
        origin_by_name.update({name: "private project" for name in names})
        for folder in folders:
            is_inside = root in folder.parents and not any(part.startswith(".") for part in folder.relative_to(root).parts)
            if is_inside:
                origin_by_name.setdefault(folder.name, f"folder of {root.name}")
    return origin_by_name


def private_github_names() -> dict[str, str]:
    """The private repositories of the user's GitHub account, when `gh` is signed in."""
    try:
        private_repositories = subprocess.run(
            ["gh", "repo", "list", "--visibility", "private", "--limit", "500", "--json", "name"],
            capture_output=True, text=True, timeout=20)
        return {repository["name"]: "private repository on GitHub" for repository in json.loads(private_repositories.stdout)}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def mailbox_names() -> dict[str, str]:
    """The user name of each private address in git's configuration: it leads back to the address."""
    addresses = {address for address in git_setting("--get-all", "user.email") if address.count("@") == 1}
    return {address.partition("@")[0]: "user name of your email address" for address in addresses
            if is_private(*address.lower().split("@"))}


def common_words() -> set[str]:
    try:
        return COMMON_NAMES | set(DICTIONARY.read_text(encoding="utf-8", errors="replace").lower().split())
    except OSError:
        return set(COMMON_NAMES)


def suggestions() -> list[Suggestion]:
    """The names to propose, the ones already on the list left out."""
    listed, declined = ({word.casefold() for word in words} for words in (private_words(), declined_words()))
    common = common_words()
    # A name is compared as the files keep it.
    origin_by_name = {without_marks(name): origin for name, origin in
                      {**private_github_names(), **private_project_names(), **mailbox_names()}.items()}
    return [Suggestion(name, origin, is_ambiguous(name, common), name.casefold() in declined)
            for name, origin in sorted(origin_by_name.items(), key=str)
            if not fault_of(name) and name.casefold() not in listed]


def is_ambiguous(name: str, common: set[str]) -> bool:
    """Whether the name also turns up in texts about something else: a dictionary word, its plural, or three letters."""
    return len(name) <= MIN_WORD_CHARS or not common.isdisjoint((name.lower(), name.lower().removesuffix("s")))


def pick(proposed: list[Suggestion]) -> list[str] | None:
    """Ask in the terminal which names to keep; None when the user leaves."""
    chosen = {number for number, suggestion in enumerate(proposed, 1) if suggestion.is_ticked}
    while True:
        for number, suggestion in enumerate(proposed, 1):
            print(f"  [{'x' if number in chosen else ' '}] {number:>3}. {suggestion.word}  ({suggestion.note})")
        try:
            answer = input("Numbers to switch on or off, Enter to save the ones with an x, q to leave: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if answer.lower() == "q":
            return None
        if not answer:
            return [suggestion.word for number, suggestion in enumerate(proposed, 1) if number in chosen]
        chosen ^= {int(number) for number in re.findall(r"\d+", answer) if 1 <= int(number) <= len(proposed)}


# The commands

def needs_terminal(task: str) -> bool:
    """Whether to refuse, because no person is typing: an agent must leave this decision to the user."""
    if sys.stdin.isatty():
        return False
    print(f"kulmine: {task} is for the user alone. Ask them to run this command in their terminal.", file=sys.stderr)
    return True


def suggest() -> int:
    if needs_terminal("The choice of the private names"):
        return 1
    print("Looking for the names of your private projects...", flush=True)
    proposed = suggestions()
    if not proposed:
        print("No new name found. Add yours with `kulmine privacy words add NAME`.")
        return 0
    chosen_words = pick(proposed)
    if chosen_words is None:
        print("Nothing saved.")
        return 1
    change_words(chosen_words, declined=[suggestion.word for suggestion in proposed])
    print(f"Added {counted(len(chosen_words), 'word')} to {WORDS_FILE}. Clients and people are missing: add them there, or with "
          "`kulmine privacy words add NAME`.")
    return 0


def words(action: str | None, names: list[str]) -> int:
    if action == "suggest":
        return suggest()
    if action == "add":
        try:
            change_words([typed_name(name) for name in names])
        except UnfindableName as refusal:
            print(f"kulmine: {refusal}", file=sys.stderr)
            return 1
    elif action == "remove":
        change_words(declined=map(without_marks, names))
    print("\n".join([*private_words(), f"({WORDS_FILE})"]))
    return 0


def check(revisions: list[str]) -> int:
    selection = revisions or ["HEAD", "--not", "--remotes"]
    commits = git("rev-list", "--reverse", *selection, "--").split()
    personal_data_places = places_by_match(texts_of(commits), PersonalData(private_words(), Path.home()))
    if not personal_data_places:
        print(f"No personal data in {counted(len(commits), 'commit')}.")
        return 0
    print(f"Personal data in {counted(len(commits), 'commit')}:\n\n{report(personal_data_places)}")
    return 1


def allow(codes: list[str]) -> int:
    wrong_codes = [code for code in codes if not re.fullmatch(r"[0-9a-f]{8}", code)]
    if wrong_codes:
        print(f"kulmine: no such code: {', '.join(wrong_codes)}. The report of a stopped push shows each code in brackets.",
              file=sys.stderr)
        return 1
    if needs_terminal("Letting personal data through"):
        return 1
    for code in set(codes) - set(git_setting("--get-all", ALLOWED)):
        git("config", "--add", ALLOWED, code)
    print("Allowed in this repository. Push again.")
    return 0


def add_hook() -> int:
    root = checkout(os.getcwd())
    if root is None:
        print("kulmine: open a git repository first.", file=sys.stderr)
        return 1
    forget_missing_folders(root)
    try:
        install(root)
    except Obstacle as obstacle:
        print(f"kulmine: {obstacle}.", file=sys.stderr)
        return 1
    print("kulmine checks each push from this repository.")
    return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine privacy", description=(__doc__ or "").partition("\n\n")[2],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check").add_argument("revisions", nargs="*")
    words_parser = commands.add_parser("words")
    words_parser.add_argument("action", nargs="?", choices=("add", "remove", "suggest"))
    words_parser.add_argument("names", nargs="*")
    commands.add_parser("allow").add_argument("codes", nargs="+")
    commands.add_parser("install")
    options = parser.parse_args(arguments)
    try:
        if options.command == "check":
            return check(options.revisions)
        if options.command == "words":
            return words(options.action, options.names)
        return allow(options.codes) if options.command == "allow" else add_hook()
    except Failed as failure:
        print(f"kulmine: {failure}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
