"""The Settings screen: a tab that stays open while the app behind it changes, and the parts of kulmine to set up. node runs the
screen's script on the answers of the app. Run with `python3 -m unittest`."""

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
sys.path.insert(0, str(HERE))
import settings  # noqa: E402
import setup  # noqa: E402

SCRIPT = re.search(r'<script type="module">(.*?)</script>', (HERE / "settings.html").read_text(encoding="utf-8"), re.S)[1]
# The scripts the screen imports are the app's own, except the ones that need a real page.
STUB_BY_SCRIPT = {
    "/shared.js": """export const {read, post, toast, hideToast} = globalThis.app;
        export const isInTextField = () => false;
        export const tellFailure = error => toast(`Not saved. ${error.message}`);""",
    "/reason_menu.js": "export const askReason = () => {};",
    "/kb_tree.js": "export const keepFocus = (element, draw) => draw();",
    "/setup_forms.js": """export const formIn = hash => hash === "#languages" ? "languages" : "";
        export const drawForm = (element, name, options) => { globalThis.openForm = {name, ...options}; };""",
}
# The minimal browser for the script: one element for each selector, new controls each time the script draws the switches, the
# radio buttons of the verifier, and an app that gives one of `answers` to each request, null when it is stopped. The requests on
# the parts to set up take the next of `setupAnswers`, and the last one again after it.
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
  scrollIntoView() { this.isScrolledTo = true; },
});
const elements = {}, drawings = [], toasts = [], radios = ["never", "adaptive", "always"].map(value => ({ value }));
const controls = () => Object.entries(elements).filter(([selector]) => selector.startsWith("#setting-"));
elements["#switches"] = { ...element(), set innerHTML(markup) {
  drawings.push(markup);
  for (const [selector] of controls()) delete elements[selector];
} };
let pollApp = null;
globalThis.setInterval = pollCallback => { pollApp = pollCallback; };
const document = { ...element(), visibilityState: "visible", querySelector: selector => elements[selector] ??= element(),
  querySelectorAll: selector => selector === 'input[name="manual_steps"]' ? radios : [] };
elements["#failure"] = { ...element(), hidden: true };
elements["#form"] = { ...element(), hidden: true };
const tab = element(), location = { hash: address, pathname: "/settings" };
const answerNext = async () => {
  const answer = answers.shift();
  if (!answer) throw new Error("kulmine's web app is not running.");
  if (answer.error) throw Object.assign(new Error(answer.error), { answer });
  return answer;
};
const setupChanges = [];
const askApp = async (path, body) => {
  if (!path.startsWith("/api/setup")) return answerNext();
  if (body) setupChanges.push([path, body]);
  return setupAnswers.length > 1 ? setupAnswers.shift() : setupAnswers[0];
};
Object.assign(globalThis, { document, location, history: { pushState: () => { location.hash = ""; } }, scrollTo: () => {},
  addEventListener: tab.addEventListener.bind(tab),
  app: { read: askApp, post: askApp, toast: text => toasts.push(text), hideToast: () => toasts.push("") } });
const hasStep = () => elements["#setup"].innerHTML.includes("next-step");
const print = shown => console.log(JSON.stringify(shown));
const settled = () => new Promise(resolve => setTimeout(resolve));
await import(`data:text/javascript,${encodeURIComponent(script)}`);
await settled();
"""
# Two steps of a test: the user comes back to the tab, and the tab prints the state of the screen.
COME_BACK = "await tab.onfocus();"
PRINT_SCREEN = """print({ drawing: drawings.at(-1), controls: controls(), project: elements["#project"].textContent,
  isFailed: !elements["#failure"].hidden, reason: elements["#reason"].innerHTML });"""
SKIP_THE_STEP = """await elements["#setup"].onclick({ target: {
  closest: selector => selector === "[data-skip]" ? { dataset: { skip: "project" } } : null } });"""
PROJECT_STEP = {"key": "project", "owner": "project", "name": "Project files", "benefit": "Fits kulmine to the project.",
                "n_of_steps_left": 3,
                "action": {"words": "Prepare the project", "screen": "", "request": "/kulmine:config project",
                           "link": "claude://code/new"}}


def turned_off(part_key: str) -> str:
    """The step in which the user turns a part off."""
    return f"""await elements["#switches"].onchange({{ target: {{ name: "{part_key}", value: "off" }} }}); await settled();"""


def setup_answer(**changes: object) -> dict:
    """The app's answer on the parts to set up, in a project that lacks all of them."""
    parts = [{"key": part.key, "name": part.name, "owner": part.owner, "benefit": part.benefit, "status": setup.MISSING,
              "detail": "", "is_skipped": False, "action": {"words": "Set up", "screen": "/kb", "request": ""}}
             for part in setup.PARTS]
    return {"project": "shop", "next": PROJECT_STEP, "suggestion": None, "parts": parts, "change": "",
            "uncommitted": {"files": [], "request": "", "link": ""}, **changes}


def parts_with(key: str, **changes: object) -> list[dict]:
    return [{**part, **changes} if part["key"] == key else part for part in setup_answer()["parts"]]


class Screen(unittest.TestCase):
    """A Settings screen on a project in a temporary folder, for its test cases."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        self.root.mkdir()

    def answer(self, **environment: str) -> dict:
        """The app's answer on the project's choices, with every switch on but those `environment` turns off."""
        switches = dict.fromkeys((setting.switch for setting in settings.SETTINGS if setting.switch), settings.ON)
        with mock.patch.dict(os.environ, {**switches, **environment}):
            return settings.snapshot(self.root)

    def printed(self, answers: list[dict | None], steps: str, setup_answers: list[dict] | None = None, address: str = "") -> list:
        """The JSON lines `steps` print in a tab opened on the first of `answers`, at the hash `address`."""
        constant_by_name = {"answers": answers, "setupAnswers": setup_answers or [setup_answer()], "address": address,
                            "script": SCRIPT, "folder": str(HERE), "stubByScript": STUB_BY_SCRIPT}
        declarations = "".join(f"const {constant_name} = {json.dumps(constant)};\n" for constant_name, constant in constant_by_name.items())
        tab_script = declarations + BROWSER + steps
        node_process = subprocess.run(["node", "--input-type=module", "-"], input=tab_script, capture_output=True, text=True)
        self.assertEqual(node_process.returncode, 0, node_process.stderr)
        return [json.loads(line) for line in node_process.stdout.splitlines()]


@unittest.skipUnless(shutil.which("node"), "node runs the screen's script")
class Switches(Screen):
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

    def test_an_address_that_names_a_switch_leads_to_it(self) -> None:
        steps = 'print(controls().filter(([, control]) => control.isScrolledTo).map(([selector]) => selector));'
        for address, selectors in (("#manual_steps", ["#setting-manual_steps-name"]), ("", []), ("#telemetry", [])):
            with self.subTest(address):
                self.assertEqual(self.printed([self.answer()], steps, address=address), [selectors])
        with self.subTest("a screen already open"):
            later_steps = 'location.hash = "#manual_steps"; tab.onpopstate();' + steps
            self.assertEqual(self.printed([self.answer()], later_steps), [["#setting-manual_steps-name"]])

    def test_an_answer_with_another_choice_only_moves_its_control(self) -> None:
        """A new drawing would blur the focused control."""
        today = self.answer()
        settings.choose(self.root, "commit_notes", settings.OFF)
        self.assertEqual(self.printed([today, self.answer()], COME_BACK + """
            print([drawings.length, elements["#setting-commit_notes"]["aria-checked"]]);"""), [[1, "false"]])

    def test_the_undo_history_lasts_until_the_parts_change(self) -> None:
        today = self.answer()
        for reopened, n_of_answers_left, is_undo_disabled in ((today, 0, False), (self.answer(KULMINE_STYLE="off"), 1, True)):
            self.assertEqual(self.printed([today, today, reopened, today], turned_off("commit_notes") + COME_BACK + """
                const { disabled } = elements["#undo"];
                await elements["#undo"].onclick(); await settled(); print([answers.length, disabled]);"""),
                             [[n_of_answers_left, is_undo_disabled]])

    def test_a_change_and_its_undo_name_the_part_and_the_choice(self) -> None:
        today = self.answer()
        self.assertEqual(self.printed([today] * 4, turned_off("commit_notes") + """
            await elements["#undo"].onclick(); await settled();
            await elements["#switches"].onchange({ target: { name: "manual_steps", value: "always" } }); await settled();
            print(toasts.filter(Boolean));"""),
                         [["Turned off Note on each commit", "Undone: Turned off Note on each commit",
                          "Set Manual steps to Always"]])

    def test_a_refused_choice_goes_back(self) -> None:
        today = self.answer()
        self.assertEqual(self.printed([today, {"error": "The disk is full."}, today], """
            for (const radio of radios) radio.checked = radio.value === "always";
            await elements["#switches"].onchange({ target: { name: "manual_steps", value: "always" } }); await settled();
            print([radios.map(radio => radio.checked), toasts.at(-1), elements["#failure"].hidden]);"""),
                         [[[False, True, False], "Not saved. The disk is full.", True]])

    def test_a_choice_stays_when_a_reading_from_before_it_arrives_later(self) -> None:
        """The click on an option may also bring the focus back to the window, and that focus starts a reading."""
        earlier = self.answer()
        settings.choose(self.root, "manual_steps", "always")
        self.assertEqual(self.printed([earlier, earlier, self.answer()], """
            setupAnswers.unshift(new Promise(resolve => setTimeout(resolve, 20, setupAnswers[0])));
            const reading = tab.onfocus();
            await elements["#switches"].onchange({ target: { name: "manual_steps", value: "always" } });
            await reading; await settled(); print(radios.map(radio => radio.checked));"""), [[False, False, True]])

    def test_a_stopped_app_shows_one_reason_until_it_answers_again(self) -> None:
        today = self.answer()
        print_failure = """print([elements["#reason"].innerHTML, elements["#settings"].hidden, toasts.at(-1),
            document.activeElement === elements["#retry"]]);"""
        self.assertEqual(self.printed([today, None, None, today], turned_off("commit_notes") + print_failure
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


@unittest.skipUnless(shutil.which("node"), "node runs the screen's script")
class PartsToSetUp(Screen):
    def drawn(self, **changes: object) -> str:
        """The HTML of the parts for the answer with these `changes`."""
        [markup] = self.printed([self.answer()], 'print(elements["#setup"].innerHTML);', [setup_answer(**changes)])
        return markup

    def test_the_next_step_comes_first_then_the_projects_parts_and_the_users(self) -> None:
        markup = self.drawn()
        places = [markup.index(words) for words in ("3 steps left", "Project</h2>", "Personal</h2>")]
        self.assertEqual(places, sorted(places))
        self.assertIn("or type <code>/kulmine:config project</code>", markup)
        self.assertEqual(markup.count('aria-label="To set up"'), len(setup.PARTS))

    def test_the_card_names_the_last_step_then_a_suggestion_then_goes(self) -> None:
        self.assertIn("Last step", self.drawn(next={**PROJECT_STEP, "n_of_steps_left": 1}))
        self.assertIn('aria-label="Suggested"', self.drawn(next=None, suggestion={**PROJECT_STEP, "reason": "It has a login."}))
        self.assertNotIn("next-step", self.drawn(next=None))

    def test_a_part_shows_its_state(self) -> None:
        self.assertIn("Workspace acme", self.drawn(parts=parts_with("linear", status=setup.READY, detail="Workspace acme")))
        self.assertIn("Skipped. ", self.drawn(parts=parts_with("linear", status=setup.SKIPPED, is_skipped=True)))
        self.assertNotIn('data-part="linear"', self.drawn(parts=parts_with("linear", status=setup.NOT_NEEDED)))

    def test_the_files_a_form_changed_wait_for_a_commit(self) -> None:
        uncommitted = {"files": [".mcp.json", ".kulmine/config.json"], "request": "/kulmine:config commit", "link": "claude://code/new"}
        self.assertIn("2 files to commit", self.drawn(uncommitted=uncommitted))

    def test_a_skipped_step_comes_back_with_undo(self) -> None:
        after_skip, after_undo = setup_answer(change="c1", next=None), setup_answer(change="c2")
        skip_message = "Skipped Project files for everyone on the project"
        self.assertEqual(self.printed([self.answer()], SKIP_THE_STEP + """print(hasStep());
            await elements["#undo"].onclick(); print(hasStep());
            await elements["#redo"].onclick(); print([hasStep(), setupChanges, toasts]);""",
                                      [setup_answer(), after_skip, after_undo, {**after_skip, "change": "c3"}]),
                         [False, True, [False, [["/api/setup/skip", {"name": "project", "is_skipped": True}],
                                                ["/api/setup/restore", {"change": "c1"}], ["/api/setup/restore", {"change": "c2"}]],
                                        [skip_message, f"Undone: {skip_message}", f"Redone: {skip_message}"]]])

    def test_a_form_takes_the_place_of_the_list_until_the_user_ends_it(self) -> None:
        self.assertEqual(self.printed([self.answer()], """
            print([openForm.name, elements["#form"].hidden, openForm.isOpen()]);
            openForm.onDone({ ...openForm.setup, next: null, change: "c1" }, "Changed the languages");
            print([elements["#form"].hidden, location.hash, toasts.at(-1), elements["#undo"].disabled, hasStep()]);""",
                                      address="#languages"),
                         [["languages", False, True], [True, "", "Changed the languages", False, False]])


if __name__ == "__main__":
    unittest.main()
