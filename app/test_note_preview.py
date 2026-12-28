"""The preview of a note, used in a headless Chrome as the user would: the clicks on Back, the move of a note to another folder and
its undo. Run with `python3 -m unittest`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_note_html import browser, report_of  # noqa: E402

SCREEN = """<!doctype html><meta charset="utf-8"><a id="term" class="k-term" href="#">Drawdown</a><pre id="report"></pre>
<script type="module">
import {newNote, placeNotes, showNote} from "/note_preview.js";
const paused = () => new Promise(resolve => setTimeout(resolve, 100));
const find = selector => document.querySelector(selector);
const isShown = selector => find(selector).checkVisibility();
const pathShown = () => find(".k-note-path").innerText.replace(/\\s+/g, "");
// A mouse press on the topmost element at a point of the window, with the events a browser sends for it.
const press = ({x, y}) => {
  const element = document.elementFromPoint(x, y);
  for (const name of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
    if (name === "click" && element.closest("button")?.disabled) return;
    const EventType = name.startsWith("pointer") ? PointerEvent : MouseEvent;
    element.dispatchEvent(new EventType(name, {bubbles: true, cancelable: true, detail: 1, clientX: x, clientY: y}));
  }
};
const centerOf = selector => {
  const {left, top, width, height} = find(selector).getBoundingClientRect();
  return {x: left + width / 2, y: top + height / 2};
};
const moveTo = async folder => {
  press(centerOf(".k-note-path"));
  await paused();
  press(centerOf(`.k-tree-row[data-folder="${folder}"]`));
  await paused();
};
const moveToRatios = () => moveTo("Ratios");
const term = {name: "Drawdown", folder: "Risk", note: newNote("Drawdown", "", [find("#term")])};
await placeNotes([term]);
await paused();
showNote(term.note, find("#term"));
await paused();
const report = {};
STEPS
find("#report").textContent = JSON.stringify(report);
</script>"""
# The real editor loads its modules from the internet. This one keeps the function that follows a link, for the test to call.
EDITOR = """export const createNoteEditor = ({onLink}) => {
  window.follow = onLink;
  return {show: () => true, replace() {}, place: () => null, focus() {}, refresh() {}};
};"""
SCRIPTS = ("actions.js", "folder_picker.js", "note_preview.js", "shared.js", "tree.js")


class Kb:
    """A knowledge base (KB) of two notes, with the app's answers about it and the moves the preview asked for."""

    def __init__(self) -> None:
        self.path_by_name = {"Drawdown": "Risk/Drawdown.md", "Sharpe ratio": "Ratios/Sharpe ratio.md"}
        self.moves: list[tuple[str, str]] = []

    def note(self, path: str) -> dict:
        return {"path": path, "exists": True, "content": "A note.", "url": "/kb", "breadcrumb": path[:-len(".md")].split("/")}

    def answer(self, address: str, body: dict) -> dict:
        if address == "/api/kb/terms":
            return {"kb": "/Notes", "name": "Notes", "folders": ["Ratios", "Risk"],
                    "terms": [self.note(self.path_by_name[term["name"]]) for term in body["terms"]]}
        if address == "/api/kb/link":
            return self.note(self.path_by_name[body["target"].rpartition("/")[2]])
        if body["from"]:
            self.moves.append((body["from"], body["path"]))
            self.path_by_name[Path(body["path"]).stem] = body["path"]
        return self.note(body["path"])


@unittest.skipUnless(browser(), "a headless Chrome shows the preview")
class NotePreview(unittest.TestCase):
    def setUp(self) -> None:
        self.kb = Kb()

    def report(self, steps: str) -> dict:
        content_by_path = {"/": ("text/html", SCREEN.replace("STEPS", steps).encode()), "/note_editor.js": ("text/javascript", EDITOR.encode()),
                           **{f"/{script}": ("text/javascript", (HERE / script).read_bytes()) for script in SCRIPTS}}
        return report_of(content_by_path, self.kb.answer)

    def test_one_click_too_many_on_back_leaves_the_folder_tree_closed(self) -> None:
        report = self.report("""
            report.isBackShownFirst = isShown('.k-note [data-act="back"]');
            await follow({target: "Sharpe ratio"}, false);
            await paused();
            report.linkedNote = pathShown();
            const backPlace = centerOf('.k-note [data-act="back"]');
            for (const _ of [1, 2, 3]) { press(backPlace); await paused(); }
            Object.assign(report, {firstNote: pathShown(), isTreeOpen: find(".k-note-path").ariaExpanded === "true", isPreviewOpen: isShown(".k-note")});
            find('.k-note [data-act="close"]').click();
            showNote(term.note, find("#term"));
            await paused();
            report.isBackShownAnew = isShown('.k-note [data-act="back"]');""")
        self.assertEqual(report, {"isBackShownFirst": False, "linkedNote": "Ratios›Sharperatio", "firstNote": "Risk›Drawdown", "isTreeOpen": False,
                                  "isPreviewOpen": True, "isBackShownAnew": False})
        self.assertEqual(self.kb.moves, [])

    def test_one_click_brings_a_moved_note_back(self) -> None:
        report = self.report("""
            await moveToRatios();
            Object.assign(report, {moved: pathShown(), toast: find(".k-ui-toast span")?.textContent});
            if (find(".k-ui-toast button")) press(centerOf(".k-ui-toast button"));
            await paused();
            Object.assign(report, {isFocusKept: find(".k-note").contains(document.activeElement), undone: pathShown(), undoneToast: find(".k-ui-toast").textContent, isPreviewOpen: isShown(".k-note")});""")
        self.assertEqual(report, {"moved": "Ratios›Drawdown", "toast": "Moved Drawdown to Ratios", "isFocusKept": True, "undone": "Risk›Drawdown",
                                  "undoneToast": "Undone: Moved Drawdown to Ratios", "isPreviewOpen": True})
        self.assertEqual(self.kb.moves, [("Risk/Drawdown.md", "Ratios/Drawdown.md"), ("Ratios/Drawdown.md", "Risk/Drawdown.md")])

    def test_a_move_after_a_failed_undo_reads_as_a_move(self) -> None:
        report = self.report("""
            await moveToRatios();
            const {fetch} = window;
            window.fetch = async () => { throw new Error("stopped"); };
            press(centerOf(".k-ui-toast button"));
            await paused();
            report.failure = find(".k-note-status").textContent;
            window.fetch = fetch;
            await moveToRatios();
            await moveTo("");
            report.toast = find(".k-ui-toast span").textContent;""")
        self.assertRegex(report["failure"], "^Not saved")
        self.assertEqual(report["toast"], "Moved Drawdown to Notes")

    def test_the_key_takes_a_move_back_after_the_preview_closed(self) -> None:
        self.report("""
            await moveToRatios();
            find('.k-note [data-act="close"]').click();
            document.dispatchEvent(new KeyboardEvent("keydown", {key: "z", metaKey: true, bubbles: true, cancelable: true}));
            await paused();""")
        self.assertEqual(self.kb.moves[-1], ("Ratios/Drawdown.md", "Risk/Drawdown.md"))


if __name__ == "__main__":
    unittest.main()
