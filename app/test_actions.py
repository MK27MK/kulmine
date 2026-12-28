"""The app's one list of icons and actions, `actions.js`, against the app's scripts and screens: no file draws an icon of its own,
and each name a file asks for is on the list. Run with `python3 -m unittest`."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACTIONS_FILE = HERE / "actions.js"
# The dock draws the sections of the app and the Architecture screen its map: neither drawing is an icon of an action.
OWN_DRAWINGS = ("nav.js", "architecture.html", "architecture_")
ACTION_USE = re.compile(r"""\b(?:toolHTML|menuRowHTML)\(\s*"(\w+)"|\bdata-tool="(\w+)\"""")
ICON_USE = re.compile(r"""\biconHTML\(\s*"(\w+)"|\bdata-icon="(\w+)\"""")
# A button that holds an icon and nothing else, written by hand.
HANDMADE_TOOL = re.compile(r"<button\b[^>]*>\s*(?:\$\{iconHTML\([^}]*\)\}|<span data-icon=\"\w+\"></span>)\s*</button>")


def names_in(block: str) -> set[str]:
    """The keys of an object of `actions.js`, `DRAWINGS` or `ACTIONS`."""
    block_match = re.search(rf"const {block} = \{{\n(.*?)\n\}};", ACTIONS_FILE.read_text(encoding="utf-8"), re.DOTALL)
    assert block_match, f"actions.js has no {block}"
    return set(re.findall(r"^  (\w+):", block_match[1], re.MULTILINE))


def files_with_controls() -> list[Path]:
    return sorted(file for pattern in ("*.js", "*.html") for file in HERE.glob(pattern) if file != ACTIONS_FILE)


def names_used(use: re.Pattern[str]) -> set[str]:
    """The names the scripts and the screens ask for."""
    return {script_name or html_name for file in files_with_controls()
            for script_name, html_name in use.findall(file.read_text(encoding="utf-8"))}


class Actions(unittest.TestCase):
    def test_no_file_draws_an_icon_of_its_own(self) -> None:
        drawing_files = [file.name for file in files_with_controls()
                         if "<svg" in file.read_text(encoding="utf-8") and not file.name.startswith(OWN_DRAWINGS)]
        self.assertEqual(drawing_files, [], "add the drawing to DRAWINGS in actions.js and use iconHTML or toolHTML")

    def test_no_file_builds_a_tool_by_hand(self) -> None:
        handmade_tools_by_file = {file.name: handmade_tools for file in files_with_controls()
                                  if (handmade_tools := HANDMADE_TOOL.findall(file.read_text(encoding="utf-8")))}
        self.assertEqual(handmade_tools_by_file, {}, "a button with an icon alone comes from toolHTML, with its name and its tooltip")

    def test_each_action_in_use_is_on_the_list(self) -> None:
        self.assertEqual(names_used(ACTION_USE) - names_in("ACTIONS"), set())

    def test_each_icon_in_use_has_a_drawing(self) -> None:
        icons_of_actions = set(re.findall(r'icon: "(\w+)"', ACTIONS_FILE.read_text(encoding="utf-8")))
        self.assertEqual((icons_of_actions | names_used(ICON_USE)) - names_in("DRAWINGS"), set())


if __name__ == "__main__":
    unittest.main()
