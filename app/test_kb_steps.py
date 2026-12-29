"""The back and forward arrows of the knowledge base (KB) screen: the file each one leads to, and when the screen dims it. node runs
`kb_steps.js` over a model of the browser's history. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# A browser with one tab, and the KB screen as `kb_screen.js` ties it to the arrows. The history keeps entries of any screen: a
# move to an entry of the same load of the KB screen is a `popstate`, any other move loads the screen again.
#
# Each action of a test is a word: a file to open (`a`), `list`, `<` and `>` for the arrows, `back` and `forward` for the
# browser's own buttons, `home` and `kb` for a link to that screen, `reload`, and `delete:a`. After each one the script prints
# the file on the screen and the enabled arrows. It fails when an arrow leads to a file other than its nearest one.
BROWSER = """
import {registerHooks} from "node:module";
import {pathToFileURL} from "node:url";
registerHooks({resolve: (name, context, next) => next(name.startsWith("/") ? pathToFileURL(folder + name).href : name, context)});
const stored = {}, deletedFiles = new Set(), entries = [{path: "/", hash: "", state: null, load: 0}];
let shown = 0, n_of_loads = 0;
const entryNow = () => entries[shown], isOnKB = () => entryNow().path === "/kb";
globalThis.sessionStorage = {getItem: key => stored[key] ?? null, setItem: (key, text) => { stored[key] = text; }};
globalThis.location = {get hash() { return entryNow().hash; }, get href() { return entryNow().path + entryNow().hash; }, pathname: "/kb"};
const hashIn = address => address.includes("#") ? address.slice(address.indexOf("#")) : "";
globalThis.history = {
  get state() { return structuredClone(entryNow().state); },
  replaceState(state, _, address) { Object.assign(entryNow(), {state: structuredClone(state), hash: hashIn(address)}); },
  pushState(state, _, address) { append({path: "/kb", state: structuredClone(state), hash: hashIn(address), load: entryNow().load}); },
  go(distance) { moveTo(shown + distance); },
};
const {arrive, leave, open, readFilesWith, step, stepsHTML} = await import("/kb_steps.js");
const fileIn = hash => hash && !deletedFiles.has(hash) ? hash : "";
readFilesWith(fileIn);
function append(entry) {
  entries.splice(shown + 1, Infinity, entry);
  shown++;
}
function moveTo(index) {
  if (!entries[index]) return;
  const loadBefore = entryNow().load;
  if (isOnKB() && entries[index].load !== loadBefore) leave();
  shown = index;
  if (isOnKB()) arrive();
}
function load(path) {
  if (isOnKB()) leave();
  append({path, hash: path === "/kb" ? lastHash : "", state: null, load: ++n_of_loads});
  if (isOnKB()) arrive();
}
let lastHash = "";
const nearestFile = direction => {
  const {files, index} = JSON.parse(stored["kulmine.kb.steps"]), others = direction < 0 ? files.slice(0, index).reverse() : files.slice(index + 1);
  return others.map(({file}) => fileIn(file)).find(file => file && file !== fileIn(files[index]?.file ?? ""));
};
function press(action, direction) {
  const expected = nearestFile(direction);
  step(action);
  if (expected && (!isOnKB() || entryNow().hash !== expected)) throw new Error(`${action} led to ${location.href}, not to ${expected}`);
}
const MOVES = {"<": () => press("stepBack", -1), ">": () => press("stepForward", 1), back: () => moveTo(shown - 1), forward: () => moveTo(shown + 1),
  list: () => open(""), home: () => load("/"), kb: () => load("/kb"), reload: () => { leave(); arrive(); }};
for (const action of actions) {
  if (action.startsWith("delete:")) deletedFiles.add(`#${action.slice(7)}`);
  else if (MOVES[action]) { if (isOnKB() || ["home", "kb", "back", "forward"].includes(action)) MOVES[action](); }
  else if (isOnKB() && location.hash !== `#${action}`) open(`#${action}`);
  if (isOnKB() && location.hash) lastHash = location.hash;
}
const enabledArrows = [...stepsHTML().matchAll(/data-act="step(\\w+)"([^>]*)/g)].filter(([, , attributes]) => !attributes.includes("disabled")).map(([, name]) => name);
console.log(JSON.stringify([isOnKB() ? location.hash.slice(1) : "home", ...enabledArrows]));
"""


@unittest.skipUnless(shutil.which("node"), "node runs the script")
class Steps(unittest.TestCase):
    def after(self, actions: str) -> list[str]:
        """The file on the screen after the actions, then the enabled arrows."""
        script = f"const folder = {json.dumps(str(HERE))}, actions = {json.dumps(actions.split())};\n{BROWSER}"
        node_process = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(node_process.returncode, 0, f"{actions}\n{node_process.stderr}")
        return json.loads(node_process.stdout)

    def test_each_arrow_leads_to_the_file_beside(self) -> None:
        self.assertEqual(self.after("kb a b c <"), ["b", "Back", "Forward"])
        self.assertEqual(self.after("kb a b c < < >"), ["b", "Back", "Forward"])

    def test_an_arrow_with_nowhere_to_go_is_dimmed(self) -> None:
        self.assertEqual(self.after("kb a"), ["a"])
        self.assertEqual(self.after("kb a b"), ["b", "Back"])
        self.assertEqual(self.after("kb a b <"), ["a", "Forward"])

    def test_a_new_file_replaces_the_ones_ahead(self) -> None:
        self.assertEqual(self.after("kb a b c < < d"), ["d", "Back"])

    def test_the_arrows_pass_over_the_list_and_a_deleted_note(self) -> None:
        self.assertEqual(self.after("kb a list b <"), ["a", "Forward"])
        self.assertEqual(self.after("kb a b c delete:b <"), ["a", "Forward"])
        self.assertEqual(self.after("kb a b delete:b"), ["b", "Back"])

    def test_the_arrows_follow_the_buttons_of_the_browser(self) -> None:
        self.assertEqual(self.after("kb a b c back"), ["b", "Back", "Forward"])
        self.assertEqual(self.after("kb a b c < < forward"), ["b", "Back", "Forward"])

    def test_the_arrows_work_after_a_reload_and_after_another_screen(self) -> None:
        self.assertEqual(self.after("kb a b c < reload >"), ["c", "Back"])
        self.assertEqual(self.after("kb a b home kb"), ["b", "Back"])
        self.assertEqual(self.after("kb a b home kb <"), ["a", "Forward"])
        self.assertEqual(self.after("kb a b c < home back >"), ["c", "Back"])

    def test_an_arrow_never_leads_elsewhere(self) -> None:
        seeded_random = random.Random(129)
        words = ["a", "b", "c", "d", "list", "<", "<", "<", ">", ">", "back", "back", "forward", "home", "kb", "kb", "reload", "delete:d"]
        for _ in range(40):
            self.after(" ".join(["kb", *seeded_random.choices(words, k=60)]))


if __name__ == "__main__":
    unittest.main()
