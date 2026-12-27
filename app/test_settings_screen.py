"""A tab that stays on the Settings screen while the app behind it changes: node runs the screen's script on the answers of the
app. Run with `python3 -m unittest`."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hooks"))
import settings  # noqa: E402

SCRIPT = re.search(r"<script>(.*?)</script>", (HERE / "settings.html").read_text(encoding="utf-8"), re.S)[1]
# The least of a browser the script needs: one element for each selector, new controls each time the script draws the parts of
# kulmine, three radio buttons for "Verifier", and an app that gives one of `answers` to each request.
BROWSER = """
const element = () => ({
  setAttribute(name, text) { this[name] = text; },
  addEventListener(name, handler) { this[`on${name}`] = handler; },
});
const elements = {}, drawings = [], radios = [{ value: "auto" }, { value: "always" }, { value: "off" }];
const controls = () => Object.entries(elements).filter(([selector]) => selector.startsWith("#setting-"));
elements["#layers"] = { ...element(), set innerHTML(markup) {
  drawings.push(markup);
  for (const [selector] of controls()) delete elements[selector];
} };
const document = { ...element(), querySelector: selector => elements[selector] ??= element(),
  querySelectorAll: selector => selector === 'input[name="verification"]' ? radios : [] };
const tab = element(), addEventListener = tab.addEventListener.bind(tab), setTimeout = () => {}, clearTimeout = () => {};
const fetch = async () => { const answer = answers.shift(); return { ok: !answer.error, json: async () => answer }; };
const print = shown => console.log(JSON.stringify(shown));
"""
OPEN = "await new Promise(setImmediate);"
COME_BACK = "await tab.onfocus();"
PRINT_SCREEN = """print({ drawing: drawings.at(-1), controls: controls(), project: elements["#project"].textContent,
  error: elements["#error"].hidden ? "" : elements["#error"].innerHTML });"""


@unittest.skipUnless(shutil.which("node"), "node runs the screen's script")
class SettingsScreen(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        self.root.mkdir()

    def answer(self, **environment: str) -> dict:
        """The app's answer on the project's choices, with every switch on but those `environment` turns off."""
        switches = dict.fromkeys((setting.switch for setting in settings.SETTINGS if setting.switch), settings.ON)
        with mock.patch.dict(os.environ, {**switches, **environment}):
            return {"verify_skill_request": None, **settings.snapshot(self.root)}

    def printed(self, answers: list[dict], steps: str) -> list:
        """The JSON lines `steps` print in a tab opened on the first of `answers`."""
        script = f"const answers = {json.dumps(answers)}; {BROWSER} {SCRIPT} {OPEN} {steps}"
        completed = subprocess.run(["node", "--input-type=module", "-"], input=script, capture_output=True, text=True, check=True)
        return [json.loads(line) for line in completed.stdout.splitlines()]

    def test_an_open_tab_shows_what_a_new_one_shows_after_the_app_was_replaced(self) -> None:
        today, switched_off = self.answer(), self.answer(KULMINE_STYLE="off")
        with_receipts = copy.deepcopy(today)
        last_layer = with_receipts["layers"][-1]["settings"]
        last_layer.append({**last_layer[0], "key": "receipts", "label": "Receipts"})
        for change, earlier, later in (("the environment turns parts off", today, switched_off),
                                       ("the environment leaves the parts to the project", switched_off, today),
                                       ("the app has one more part", today, with_receipts),
                                       ("the app has one part less", with_receipts, today),
                                       ("the project has another name", today, {**today, "project": "bakery"})):
            with self.subTest(change):
                self.assertEqual(self.printed([earlier, later], COME_BACK + PRINT_SCREEN), self.printed([later], PRINT_SCREEN))

    def test_an_answer_with_another_choice_only_moves_its_control(self) -> None:
        """A new drawing would blur the focused control."""
        today = self.answer()
        settings.choose(self.root, "reply_checks", settings.OFF)
        self.assertEqual(self.printed([today, self.answer()], COME_BACK + """
            print([drawings.length, elements["#setting-reply_checks"]["aria-checked"]]);"""), [[1, "false"]])

    def test_the_undo_history_lasts_until_the_parts_change(self) -> None:
        today = self.answer()
        for reopened, n_of_answers_left in ((today, 0), (self.answer(KULMINE_STYLE="off"), 1)):
            self.assertEqual(self.printed([today, today, reopened, today], f"""
                await elements["#layers"].onchange({{ target: {{ name: "reply_checks", value: "off" }} }});
                {COME_BACK} await elements["#toast-undo"].onclick(); print(answers.length);"""), [n_of_answers_left])

    def test_a_refused_choice_goes_back(self) -> None:
        self.assertEqual(self.printed([self.answer(), {"error": "the disk is full"}], """
            radios[0].checked = false; radios[1].checked = true;
            await elements["#layers"].onchange({ target: { name: "verification", value: "always" } });
            print([radios.map(radio => radio.checked), elements["#toast-text"].textContent]);"""),
                         [[[True, False, False], "the disk is full"]])


if __name__ == "__main__":
    unittest.main()
