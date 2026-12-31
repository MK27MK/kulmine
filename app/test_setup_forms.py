"""The forms that set up a part of kulmine, used in a headless Chrome as the user would: the private names and the folder of the
notes. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kb_backup  # noqa: E402
from kb_sides import KBSides  # noqa: E402
from test_note_html import browser, report_of  # noqa: E402

# The frame is as wide as a desktop window: the headless browser opens a narrow one.
SCREEN = """<!doctype html><meta charset="utf-8"><iframe id="screen" src="ADDRESS" width="1440" height="900"></iframe><pre id="report"></pre>
<script type="module">
const frame = document.querySelector("#screen");
const settled = () => new Promise(resolve => setTimeout(resolve, 200));
const find = selector => frame.contentDocument.querySelector(selector);
const shownChoices = () => [...frame.contentDocument.querySelectorAll(".pick-rows label")].map(row =>
  [row.querySelector("b").textContent, row.querySelector("small")?.textContent ?? "", row.querySelector("input").checked]);
await settled();
const report = {};
STEPS
document.querySelector("#report").textContent = JSON.stringify(report);
</script>"""
# A page with one form alone. `firstText` is the text the user reads before the app answers.
FORM = """<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/workspace.css"><main></main>
<script type="module">
import {drawForm} from "/setup_forms.js";
import {drawConnection} from "/kb_settings.js";
const main = document.querySelector("main");
if (location.hash === "#kb") drawConnection(main, {connected_name: "Archive"}, () => {});
else drawForm(main, "private_words", {setup: {}, isOpen: () => true, onDone: (setup, label) => { window.label = label; }});
window.firstText = main.innerText;
</script>"""
MEDIA_TYPE_BY_SUFFIX = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
NOTES = {"path": "/Notes", "name": "Notes", "n_of_notes": 4, "folders": []}
ARCHIVE = {"path": "/Archive", "name": "Archive", "n_of_notes": 1, "folders": []}


@unittest.skipUnless(browser(), "a headless Chrome shows the forms")
class Forms(unittest.TestCase):
    def setUp(self) -> None:
        self.requests: list[tuple[str, dict]] = []

    def report(self, address: str, answer_by_path: dict[str, object], steps: str) -> dict:
        """The report of the steps on the screen at an address, with the app's answers to its readings."""
        def answer(path: str, body: dict) -> dict:
            self.requests.append((path, body))
            return {"change": ""}
        file_response_by_path = {f"/{file.name}": (MEDIA_TYPE_BY_SUFFIX[file.suffix], file.read_bytes()) for file in HERE.iterdir()
                 if file.suffix in MEDIA_TYPE_BY_SUFFIX}
        answer_response_by_path = {path: ("application/json", json.dumps(content).encode()) for path, content in answer_by_path.items()}
        screen = SCREEN.replace("ADDRESS", address).replace("STEPS", steps)
        return report_of({**file_response_by_path, **answer_response_by_path, "/form": ("text/html", FORM.encode()),
                          "/": ("text/html", screen.encode())}, answer)

    def test_the_names_left_without_a_tick_reach_the_app(self) -> None:
        suggestions = [{"word": "Flimzy", "note": "private project. You left it out.", "is_ticked": False},
                       {"word": "Zorbaco", "note": "private project", "is_ticked": True}]
        report = self.report("/form", {"/api/setup/private-words": {"words": ["Acme"], "suggestions": suggestions}}, """
            report.firstText = frame.contentWindow.firstText;
            report.choices = shownChoices();
            find('[value="Acme"]').click();
            find('[value="Zorbaco"]').click();
            find("textarea").value = "Quuxly";
            find("[type=submit]").click();
            await settled();
            report.label = frame.contentWindow.label;""")
        for phrase in ("Choose the private names", "Looking for the names of your projects"):
            self.assertIn(phrase, report["firstText"])
        self.assertEqual(report["choices"], [["Acme", "On your list", True], ["Flimzy", "private project. You left it out.", False],
                                          ["Zorbaco", "private project", True]])
        self.assertEqual(self.requests, [("/api/setup/private-words", {
            "words": [], "declined": ["Acme", "Flimzy", "Zorbaco"], "typed": ["Quuxly"]})])
        self.assertEqual(report["label"], "Saved the private names")

    def test_the_connected_folder_is_the_one_selected(self) -> None:
        report = self.report("/form#kb", {"/api/kb/known": {"folders": [ARCHIVE, NOTES], "new_folder": "/New", "has_folder_window": False}},
                             "report.choices = shownChoices();")
        self.assertEqual(report["choices"][:2], [["Archive", "Connected now. /Archive, 1 note", True], ["Notes", "/Notes, 4 notes", False]])

    def test_the_dock_stays_in_the_middle_while_the_user_chooses_the_notes_folder(self) -> None:
        report = self.report("/kb.html", {"/api/kb/state": {"kb": None}, "/api/kb/known": {
            "folders": [NOTES], "new_folder": "/New", "has_folder_window": False}}, """
            const middleOf = selector => { const {left, right} = find(selector).getBoundingClientRect(); return (left + right) / 2; };
            report.title = find(".setup-form h1").textContent;
            report.distance = Math.abs(middleOf(".dock") - frame.contentDocument.documentElement.clientWidth / 2);
            report.isClear = parseFloat(frame.contentWindow.getComputedStyle(find("#pane")).paddingBottom) > find(".dock").offsetHeight;""")
        self.assertEqual(report["title"], "Choose your notes folder")
        self.assertLess(report["distance"], 1)
        self.assertTrue(report["isClear"])

    def test_the_choice_of_another_folder_clears_the_message_of_the_earlier_step(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        kb = Path(folder.name).resolve() / "Archive"
        kb.mkdir()
        (kb / "Tea.md").write_text("Steep for three minutes.")
        state = {**KBSides(kb).state(), "kb": str(kb), "version": "1", "backup": kb_backup.backup_state(kb)}
        report = self.report("/kb.html#settings", {"/api/kb/state": state, "/api/kb/pages": {"projects": []},
                             "/api/kb/snippets": {"source": "export default []"}, "/api/kb/known": {
            "folders": [ARCHIVE, NOTES], "new_folder": "/New", "has_folder_window": False}}, """
            frame.contentWindow.eval('import("/shared.js").then(({toast}) => toast("Connected Archive"))');
            await settled();
            report.earlier = find(".k-ui-toast").innerText;
            find("[data-change-kb]").click();
            await settled();
            report.title = find(".setup-form h1").textContent;
            report.message = find(".k-ui-toast").innerText;""")
        self.assertEqual(report, {"earlier": "Connected Archive", "title": "Choose your notes folder", "message": ""})


if __name__ == "__main__":
    unittest.main()
