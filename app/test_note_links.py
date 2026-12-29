"""The links of a note, pressed in a headless Chrome as the user would: a click opens a drawn link, a drag selects its text, and a
link that shows its markdown opens with ⌘-click. Run with `python3 -m unittest`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_note_html import browser, report_of  # noqa: E402

# The real editor loads its modules from the internet. This page stands in for it: it gives the handlers a line of text and hears
# the presses they leave to the editor.
SCREEN = """<!doctype html><meta charset="utf-8"><div id="line"></div><pre id="report"></pre>
<script type="module">
import {addressOfText, describeLink, linkHandlers} from "/note_links.js";
const line = document.querySelector("#line"), opened = [], editorPresses = [];
const drawLink = written => {
  const link = document.createElement("span"), {className, attributes} = describeLink(written);
  link.className = className;
  for (const [name, text] of Object.entries(attributes)) link.setAttribute(name, text);
  link.textContent = "four scales";
  line.replaceChildren(link);
  return link;
};
const view = {posAtCoords: () => 3};
const {mousedown, click} = linkHandlers({linkAt: () => ({href: "https://example.com/written"}), open: ({href, target, part}) => opened.push({href, target, part})});
line.addEventListener("mousedown", event => { if (!mousedown(event, view)) editorPresses.push(event.clientX); });
line.addEventListener("click", event => click(event, view));
const send = (name, element, options = {}) => element.dispatchEvent(new MouseEvent(name, {bubbles: true, cancelable: true, clientX: 10, clientY: 10, ...options}));
const press = (element, options) => { for (const name of ["mousedown", "mouseup", "click"]) send(name, element, options); };
const report = {};
STEPS
document.querySelector("#report").textContent = JSON.stringify({...report, opened, editorPresses});
</script>"""


@unittest.skipUnless(browser(), "a headless Chrome presses the links")
class NoteLinks(unittest.TestCase):
    def report(self, steps: str) -> dict:
        return report_of({"/": ("text/html", SCREEN.replace("STEPS", steps).encode()), "/note_links.js": ("text/javascript", (HERE / "note_links.js").read_bytes())})

    def test_a_click_opens_a_drawn_link_and_leaves_the_cursor(self) -> None:
        report = self.report("""
            press(drawLink("https://example.com/scales"));
            press(drawLink("<https://example.com/a b>"));
            press(drawLink("Design/Tone%20of%20voice.md#Scales"));""")
        self.assertEqual(report["opened"], [{"href": "https://example.com/scales"}, {"href": "https://example.com/a b"},
                                            {"href": "Design/Tone%20of%20voice.md#Scales", "target": "Design/Tone of voice", "part": "Scales"}])
        self.assertEqual(report["editorPresses"], [])

    def test_a_double_click_opens_a_link_once(self) -> None:
        report = self.report("""
            const link = drawLink("https://example.com/scales");
            for (const detail of [1, 2]) press(link, {detail});""")
        self.assertEqual(report, {"opened": [{"href": "https://example.com/scales"}], "editorPresses": []})

    def test_a_drag_from_a_link_selects_from_where_it_started(self) -> None:
        report = self.report("""
            const link = drawLink("https://example.com/scales");
            send("mousedown", link);
            send("mousemove", link, {clientX: 14, buttons: 1});
            report.n_of_presses_before_the_drag = editorPresses.length;
            for (const clientX of [30, 60]) send("mousemove", line, {clientX, buttons: 1});
            send("mouseup", line, {clientX: 60});
            send("mousedown", link);
            send("mouseup", link);
            send("mousemove", line, {clientX: 60, buttons: 1});""")
        self.assertEqual(report, {"n_of_presses_before_the_drag": 0, "opened": [], "editorPresses": [10]})

    def test_a_link_that_shows_its_markdown_opens_with_the_command_key_alone(self) -> None:
        report = self.report("""
            line.textContent = "[four scales](https://example.com/written)";
            press(line);
            press(line, {metaKey: true});""")
        self.assertEqual(report, {"opened": [{"href": "https://example.com/written"}], "editorPresses": [10]})

    def test_a_shift_click_on_a_link_extends_the_selection(self) -> None:
        report = self.report("""press(drawLink("https://example.com/scales"), {shiftKey: true});""")
        self.assertEqual(report, {"opened": [], "editorPresses": [10]})

    def test_a_text_that_is_a_link_by_itself_has_a_whole_address(self) -> None:
        report = self.report("""report.addresses = ["https://example.com", "www.example.com", "ada@example.com", "mailto:ada@example.com"].map(addressOfText);""")
        self.assertEqual(report["addresses"], ["https://example.com", "https://www.example.com", "mailto:ada@example.com", "mailto:ada@example.com"])


if __name__ == "__main__":
    unittest.main()
