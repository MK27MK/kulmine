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

SCRIPT = re.search(r'<script type="module">(.*?)</script>', (HERE / "settings.html").read_text(encoding="utf-8"), re.S)[1]
# The scripts the screen imports are the app's own, except the two that draw on the page.
STUB_BY_SCRIPT = {
    "/shared.js": """export const {read, post, toast, hideToast} = globalThis.app;
        export const isInTextField = () => false;
        export const tellFailure = error => toast(`Not saved. ${error.message}`);""",
    "/reason_menu.js": "export const askReason = () => {};",
}
# The minimal browser for the script: one element for each selector, new controls each time the script draws the parts of
# kulmine, the radio buttons of the verifier, and an app that gives one of `answers` to each request, null when it is stopped.
BROWSER = """
import {registerHooks} from "node:module";
import {pathToFileURL} from "node:url";
registerHooks({resolve(name, context, next) {
  if (stubByScript[name]) return {url: `data:text/javascript,${encodeURIComponent(stubByScript[name])}`, shortCircuit: true};
  return next(name.startsWith("/") ? pathToFileURL(folder + name).href : name, context);
}});
const element = () => ({
  setAttribute(name, text) { this[name] = text; },
  addEventListener(name, handler) { this[`on${name}`] = handler; },
  focus() { document.activeElement = this; },
});
const elements = {}, drawings = [], toasts = [], radios = ["auto", "always", "off"].map(value => ({ value }));
const controls = () => Object.entries(elements).filter(([selector]) => selector.startsWith("#setting-"));
elements["#layers"] = { ...element(), set innerHTML(markup) {
  drawings.push(markup);
  for (const [selector] of controls()) delete elements[selector];
} };
let pollApp = null;
globalThis.setInterval = pollCallback => { pollApp = pollCallback; };
const document = { ...element(), visibilityState: "visible", querySelector: selector => elements[selector] ??= element(),
  querySelectorAll: selector => selector === 'input[name="verification"]' ? radios : [] };
elements["#failure"] = { ...element(), hidden: true };
const tab = element();
const answerNext = async () => {
  const answer = answers.shift();
  if (!answer) throw new Error("kulmine's web app is not running.");
  if (answer.error) throw Object.assign(new Error(answer.error), { answer });
  return answer;
};
Object.assign(globalThis, { document, addEventListener: tab.addEventListener.bind(tab),
  app: { read: answerNext, post: answerNext, toast: text => toasts.push(text), hideToast: () => toasts.push("") } });
const print = shown => console.log(JSON.stringify(shown));
const settled = () => new Promise(resolve => setTimeout(resolve));
await import(`data:text/javascript,${encodeURIComponent(script)}`);
await settled();
"""
# Two steps of a test: the user comes back to the tab, and the tab prints the state of the screen.
COME_BACK = "await tab.onfocus();"
PRINT_SCREEN = """print({ drawing: drawings.at(-1), controls: controls(), project: elements["#project"].textContent,
  isFailed: !elements["#failure"].hidden, reason: elements["#reason"].innerHTML });"""


def turned_off(part_key: str) -> str:
    """The step in which the user turns a part off."""
    return f"""await elements["#layers"].onchange({{ target: {{ name: "{part_key}", value: "off" }} }}); await settled();"""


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

    def printed(self, answers: list[dict | None], steps: str) -> list:
        """The JSON lines `steps` print in a tab opened on the first of `answers`."""
        constant_by_name = {"answers": answers, "script": SCRIPT, "folder": str(HERE), "stubByScript": STUB_BY_SCRIPT}
        declarations = "".join(f"const {constant_name} = {json.dumps(constant)};\n" for constant_name, constant in constant_by_name.items())
        tab_script = declarations + BROWSER + steps
        completed = subprocess.run(["node", "--input-type=module", "-"], input=tab_script, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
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
        for reopened, n_of_answers_left, is_undo_disabled in ((today, 0, False), (self.answer(KULMINE_STYLE="off"), 1, True)):
            self.assertEqual(self.printed([today, today, reopened, today], turned_off("reply_checks") + COME_BACK + """
                const { disabled } = elements["#undo"];
                await elements["#undo"].onclick(); await settled(); print([answers.length, disabled]);"""),
                             [[n_of_answers_left, is_undo_disabled]])

    def test_a_change_and_its_undo_name_the_part_and_the_choice(self) -> None:
        today = self.answer()
        self.assertEqual(self.printed([today] * 4, turned_off("reply_checks") + """
            await elements["#undo"].onclick(); await settled();
            await elements["#layers"].onchange({ target: { name: "verification", value: "always" } }); await settled();
            print(toasts.filter(Boolean));"""),
                         [["Turned off Reply checks", "Undone: Turned off Reply checks", "Set Verifier to Always"]])

    def test_a_refused_choice_goes_back(self) -> None:
        today = self.answer()
        self.assertEqual(self.printed([today, {"error": "The disk is full."}, today], """
            for (const radio of radios) radio.checked = radio.value === "always";
            await elements["#layers"].onchange({ target: { name: "verification", value: "always" } }); await settled();
            print([radios.map(radio => radio.checked), toasts.at(-1), elements["#failure"].hidden]);"""),
                         [[[True, False, False], "Not saved. The disk is full.", True]])

    def test_a_stopped_app_shows_one_reason_until_it_answers_again(self) -> None:
        today = self.answer()
        print_failure = """print([elements["#reason"].innerHTML, elements["#settings"].hidden, toasts.at(-1),
            document.activeElement === elements["#retry"]]);"""
        self.assertEqual(self.printed([today, None, None, today], turned_off("reply_checks") + print_failure
                                      + 'await elements["#retry"].onclick();' + print_failure),
                         [["kulmine&#39;s web app is not running.", True, "", True], ["", False, "", False]])

    def test_the_error_of_a_stopped_app_goes_once_the_app_answers_a_poll(self) -> None:
        today, print_failure = self.answer(), """print(elements["#failure"].hidden);"""
        self.assertEqual(self.printed([None, None, {"version": "1"}, today], print_failure + ("await pollApp();" + print_failure) * 2),
                         [False, False, True])

    def test_code_in_a_description_has_the_code_style(self) -> None:
        answer = self.answer()
        answer["layers"][0]["settings"][0]["description"] = "Run `kulmine blame <file>`."
        [drawing] = self.printed([answer], "print(drawings.at(-1));")
        self.assertIn("<p>Run <code>kulmine blame &lt;file&gt;</code>.</p>", drawing)


if __name__ == "__main__":
    unittest.main()
