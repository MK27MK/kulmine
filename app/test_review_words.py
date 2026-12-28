"""The words the review screens take from a thread or from some markdown, and the height their headings stick at: node runs the
functions of `comments.js`, `context_part.js` and `tree.js`. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The scripts import each other by their address in the app. The ones that draw on the page give empty functions.
IMPORTS = """
import {registerHooks} from "node:module";
import {pathToFileURL} from "node:url";
const drawingScripts = {
  "/shared.js": ["addStyle", "closePanel", "escapeHtml", "hideToast", "openPanel", "tellFailure", "toast"],
  "/passages.js": ["WORKED", "boxOfPassage", "describe", "findPassages", "firstWords", "goTo", "isPointIn", "rangeOf"],
};
registerHooks({resolve(address, context, next) {
  const functionNames = drawingScripts[address];
  if (functionNames) return {url: `data:text/javascript,${functionNames.map(name => `export const ${name} = () => {};`).join("")}`, shortCircuit: true};
  return next(address.startsWith("/") ? pathToFileURL(folder + address).href : address, context);
}});
const {badgeOf, newAnswerOf} = await import("/comments.js");
const {nameOfSection, plainText} = await import("/context_part.js");
const {withMarks} = await import("/note_lines.js");
"""


@unittest.skipUnless(shutil.which("node"), "node runs the scripts")
class ReviewWords(unittest.TestCase):
    def value_of(self, expression: str) -> object:
        script = f"const folder = {json.dumps(str(HERE))};{IMPORTS}console.log(JSON.stringify({expression} ?? null));"
        completed = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def test_a_new_answer_shows_on_the_button_before_the_comments_that_wait(self) -> None:
        self.assertEqual(self.value_of("[badgeOf(0, 0), badgeOf(0, 2), badgeOf(1, 2), badgeOf(3, 0)]"), [
            {"count": "", "name": "Comments"},
            {"count": "2", "name": "Comments, 2 waiting for the agent"},
            {"count": "1 new", "name": "Comments, 1 new answer, 2 waiting for the agent"},
            {"count": "3 new", "name": "Comments, 3 new answers"},
        ])

    def test_an_answer_is_new_until_the_user_reads_it_or_replies(self) -> None:
        threads = """[[{role: "user"}, {id: "a", role: "agent"}], [{role: "user"}, {id: "b", role: "agent"}],
            [{role: "user"}, {id: "c", role: "agent"}, {id: "d", role: "user"}], [{role: "user"}]]"""
        self.assertEqual(self.value_of(f"""{threads}.map(messages => newAnswerOf(messages, new Set(["b"])) ?? null)"""), ["a", None, None, None])

    def test_the_search_and_the_toast_show_the_words_of_the_open_file(self) -> None:
        words_by_markdown = {
            "- src/payments/**": "src/payments/**",
            "  - src/**/pay/**": "src/**/pay/**",
            "- Keep prices in **cents**, as `integers`.": "Keep prices in cents, as integers.",
            "- [x] Read [the guide](docs/guide.md) and [[Cart]].": "Read the guide and Cart.",
            "1. Tag the commit.\n   Push it.": "Tag the commit. Push it.",
            "| Method | Price |\n|---|---:|\n| Express | 9.90 EUR |": "Method, Price Express, 9.90 EUR",
            "```bash\nnpm test\n```": "npm test",
        }
        self.assertEqual(self.value_of(f"{json.dumps(list(words_by_markdown))}.map(plainText)"), list(words_by_markdown.values()))
        self.assertEqual(self.value_of('nameOfSection({key: "(top of the file)", heading: "(top of the file)"})'), "Top of the file")

    def test_a_disabled_passage_takes_the_bullet_only_with_the_whole_item(self) -> None:
        source = "1. Order received\n2. **Order** shipped"
        for selected, removed in {
            "Order rec": "Order rec",
            "1. Order rec": "Order rec",
            "Order received": "1. Order received",
            "received\n2. **Order": "received\n2. **Order**",
            "Order** shipped": "2. **Order** shipped",
            "Order** ship": "**Order** ship",
        }.items():
            with self.subTest(selected=selected):
                selected_from = source.index(selected)
                positions = self.value_of(f"withMarks({json.dumps(source)}, {{from: {selected_from}, to: {selected_from + len(selected)}}})")
                self.assertEqual(source[positions["from"]:positions["to"]], removed)

    def test_the_headings_follow_the_height_of_the_title_bar_after_the_drawing(self) -> None:
        self.assertEqual(self.value_of("""await (async () => {
            const resizeListeners = new Map();
            globalThis.ResizeObserver = class {
              constructor(listener) { this.listener = listener; }
              observe(element) { resizeListeners.set(element, this.listener); }
              disconnect() { resizeListeners.clear(); }
            };
            const {followHeadHeight} = await import("/tree.js");
            const heights = [], narrowBar = {offsetHeight: 363, isConnected: true}, newBar = {offsetHeight: 57, isConnected: true};
            const pane = {titleBar: narrowBar, querySelector() { return this.titleBar; }, style: {setProperty: (name, height) => heights.push(height)}};
            const keepHeadHeight = followHeadHeight(pane);
            keepHeadHeight();
            narrowBar.offsetHeight = 57;
            resizeListeners.get(narrowBar)();
            pane.titleBar = newBar;
            keepHeadHeight();
            newBar.offsetHeight = 105;
            resizeListeners.get(newBar)();
            return [heights, resizeListeners.has(narrowBar)];
        })()"""), [["363px", "57px", "57px", "105px"], False])


if __name__ == "__main__":
    unittest.main()
