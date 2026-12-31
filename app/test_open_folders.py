"""The open folders of the trees of the app, with Collapse all and Expand all. node runs `OpenFolders` of `tree.js` and `savedFolders`
of `file_list.js`. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = """
import {registerHooks} from "node:module";
import {pathToFileURL} from "node:url";
// `shared.js` draws on the page: it gives empty functions.
const shared = `data:text/javascript,${["addStyle", "hideTip", "isInTextField", "read", "toast"].map(name => `export const ${name} = () => {};`).join("")}`;
registerHooks({resolve: (name, context, next) => name === "/shared.js" ? {url: shared, shortCircuit: true} : next(name.startsWith("/") ? pathToFileURL(folder + name).href : name, context)});
const {OpenFolders, foldersAround} = await import("/tree.js");
globalThis.document = {querySelector: () => null};
const {savedFolders} = await import("/file_list.js");
"""


@unittest.skipUnless(shutil.which("node"), "node runs the script")
class OpenFolders(unittest.TestCase):
    def assert_in_node(self, expression: str, expected: object) -> None:
        script = f"const folder = {json.dumps(str(HERE))};\n{SCRIPT}\nconsole.log(JSON.stringify((() => {{ {expression} }})()));"
        node_process = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(node_process.returncode, 0, node_process.stderr)
        self.assertEqual(json.loads(node_process.stdout), expected)

    def test_the_folders_around_a_path(self) -> None:
        self.assert_in_node('return [foldersAround("a/b/c.md"), foldersAround("c.md")]', [["a", "a/b"], []])

    def test_the_view_decides_until_the_user_does(self) -> None:
        self.assert_in_node("""const folders = new OpenFolders(), before = [folders.isOpen("mine", "a"), folders.isOpen("differences", "a", {isOpenByItself: true})];
            folders.set("mine", "a", true); return [...before, folders.isOpen("mine", "a"), folders.isOpen("ai", "a")]""", [False, True, True, False])

    def test_collapse_all_closes_the_folders_of_the_open_file_too(self) -> None:
        self.assert_in_node("""const folders = new OpenFolders(); folders.set("mine", "x", true); folders.setAll("mine", false, "a/b/c.md");
            return ["a", "a/b", "x"].map(path => folders.isOpen("mine", path, {holdsSelected: path !== "x"}))""", [False, False, False])

    def test_a_file_opened_after_collapse_all_shows_its_folders(self) -> None:
        self.assert_in_node("""const folders = new OpenFolders(); folders.setAll("mine", false, "a/b.md"); return folders.isOpen("mine", "z", {holdsSelected: true})""", True)

    def test_expand_all_leaves_the_other_views_and_outlives_a_reload(self) -> None:
        self.assert_in_node("""const folders = new OpenFolders(); folders.set("ai", "a", false); folders.set("mine", "a", false); folders.setAll("mine", true);
            const reloaded = new OpenFolders(JSON.parse(JSON.stringify(folders))); return [reloaded.isOpen("mine", "a"), reloaded.isOpen("mine", "b"), reloaded.isOpen("ai", "a")]""", [True, True, False])

    def test_the_folders_kept_before_collapse_all_stay_as_the_user_left_them(self) -> None:
        self.assert_in_node("""const folders = savedFolders({isOpenByFolder: {"docs": true, "docs/guides": false}});
            return ["docs", "docs/guides", "src"].map(path => folders.isOpen("files", path))""", [True, False, False])
        self.assert_in_node("""const folders = savedFolders({isOpenByFolder: {"docs": true}, isOpenByPath: {"files:docs": false}});
            return folders.isOpen("files", "docs")""", False)


if __name__ == "__main__":
    unittest.main()
