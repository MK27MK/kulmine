"""The switches and the setup on the Architecture screen, used in a headless Chrome as the user would: the page is the app's own, and its
requests reach the functions behind the app's routes, on a project in a temporary folder. Run with `python3 -m unittest`."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "hooks")]
import architecture  # noqa: E402
import kb  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402
import switches  # noqa: E402
from test_note_html import browser, report_of  # noqa: E402

MEDIA_TYPE_BY_SUFFIX = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
# The screen in a frame as large as a window. `press` and `rest` are a click and the pointer at rest on the control a selector finds, and
# each waits for the answer of the app.
PAGE = """<!doctype html><meta charset="utf-8"><iframe id="screen" src="ADDRESS" width="WIDTH" height="900"></iframe><pre id="report"></pre>
<script type="module">
const frame = document.querySelector("#screen");
const settled = (milliseconds = 300) => new Promise(resolve => setTimeout(resolve, milliseconds));
const seen = selector => [...frame.contentDocument.querySelectorAll(selector)].find(element => element.checkVisibility());
const press = async selector => { seen(selector).click(); await settled(); };
const rest = async selector => {
  const {left, top, width, height} = seen(selector).getBoundingClientRect(), {PointerEvent} = frame.contentWindow;
  seen(selector).dispatchEvent(new PointerEvent("pointermove", {bubbles: true, pointerType: "mouse", clientX: left + width / 2, clientY: top + height / 2}));
  await settled();
};
const wordsOf = selector => seen(selector)?.innerText.replace(/\\s+/g, " ").trim() ?? "";
const toast = () => wordsOf(".k-ui-toast span"), card = () => wordsOf("#card"), address = () => frame.contentWindow.location.pathname + frame.contentWindow.location.hash;
const isOn = key => seen(`[data-switch="${key}"]`).getAttribute("aria-checked");
const report = {};
await settled(800);
STEPS
document.querySelector("#report").textContent = JSON.stringify(report);
</script>"""


class Screen(unittest.TestCase):
    """An Architecture screen on a project in a temporary folder, for its test cases."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "shop"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for patch in (mock.patch.dict(os.environ, {"HOME": folder.name}), mock.patch.object(kb, "CONFIG", Path(folder.name) / "config.json")):
            patch.start()
            self.addCleanup(patch.stop)
        for variable in ("CLAUDE_CODE_REMOTE", *switches.KEYS_BY_VARIABLE):
            os.environ.pop(variable, None)
        self.setup_requests: list[tuple[str, dict]] = []
        self.is_app_failing = False

    @property
    def config(self) -> dict:
        return settings.read_config(self.root)

    def map(self) -> dict:
        problem = ""
        try:
            settings.read_config(self.root)
        except settings.Invalid as error:
            problem = str(error)
        return {"project": "shop", "problem": problem, **architecture.snapshot(self.root)}

    def setup_state(self, **changes: object) -> dict:
        snapshot = setup.snapshot(setup.Project(self.root))
        return {**snapshot, "change": "", "uncommitted": {"files": [], "request": "", "link": ""},
                "languages": {"chosen": {"tracker": "en", "work": "en", "chat": "adaptive"}, "names": setup.LANGUAGE_BY_CODE},
                "desktop_install": {"is_running": False, "error": ""}, **changes}

    def report(self, steps: str, address: str = "#layers", width: int = 1440) -> dict:
        """What the steps report in a screen opened at an address."""
        def as_json(content: dict) -> tuple[str, bytes]:
            return "application/json", json.dumps(content).encode()

        content_by_path = {f"/{file.name}": (MEDIA_TYPE_BY_SUFFIX[file.suffix], file.read_bytes()) for file in HERE.iterdir()
                           if file.suffix in MEDIA_TYPE_BY_SUFFIX}
        with contextlib.suppress(settings.Invalid):
            content_by_path["/api/setup"] = as_json(self.setup_state())
        content_by_path |= {"/api/architecture": as_json(self.map()),
                            "/api/review/files": as_json({"files": [], "version": "1"}), "/api/review/version": as_json({"version": "1"}),
                            "/api/review/comments?side=harness": as_json({"threads": []})}
        # The address of the Settings screen, as the app forwards it.
        content_by_path["/architecture?setup"] = content_by_path["/architecture"] = content_by_path["/architecture.html"]

        def answer(path: str, body: dict) -> dict:
            if path != "/api/switches":
                self.setup_requests.append((path, body))
                # The step is skipped, or comes back.
                is_skipped = path == "/api/setup/skip" or len(self.setup_requests) % 2 == 1
                return self.setup_state(change=f"c{len(self.setup_requests)}", **({"next": None} if is_skipped else {}))
            if self.is_app_failing:
                return {"error": "The disk is full."}
            earlier = (switches.put_back(self.root, body["choices"]) if "choices" in body else settings.choose(self.root, body["setting"], body["option"])
                       if "setting" in body else switches.turn(self.root, body["key"], body["is_on"]))
            content_by_path["/api/architecture"] = as_json(self.map())
            return {"earlier": earlier, "map": self.map()}

        page = PAGE.replace("ADDRESS", f"/architecture{address}").replace("WIDTH", str(width)).replace("STEPS", steps)
        content_by_path["/"] = ("text/html", page.encode())
        return report_of(content_by_path, answer)


@unittest.skipUnless(browser(), "a headless Chrome shows the screen")
class Switches(Screen):
    def test_a_press_turns_a_piece_off_and_the_toast_says_from_when(self) -> None:
        report = self.report("""
            await press('[data-switch="skills/pages/SKILL.md"]');
            Object.assign(report, {address: address(), isOn: isOn("skills/pages/SKILL.md"), toast: toast(), lead: wordsOf("#lead"), group: wordsOf("#plans .controls-of-part .exceptions"),
              focus: frame.contentDocument.activeElement.dataset.switch ?? ""});""", "#human-agent-interaction")
        self.assertEqual(self.config, {"settings": {"skills/pages/SKILL.md": "off"}})
        self.assertEqual(report["address"], "/architecture#human-agent-interaction")
        self.assertEqual((report["isOn"], report["toast"], report["lead"], report["group"]),
                         ("false", "Disabled Pages, from the next use.", "Off in shop: Pages.", "1 off"))

    def test_the_card_of_a_control_says_what_each_state_does_and_from_when(self) -> None:
        report = self.report("""
            for (const [name, selector] of Object.entries({piece: '[data-switch="skills/handoff/SKILL.md"]', setting: '[data-setting="manual_steps"]',
              part: '[data-switch="part:context"]', skill: '[data-switch="skills/config/SKILL.md"]', fixed: '[data-fixed="hooks/guides/inject_guides.py"]', all: '[data-all="off"]'})) {
              await rest(selector);
              report[name] = card();
            }
            await rest("h2");
            report.away = card();""", "#human-agent-interaction")
        for name, phrases in {
                "piece": ["Now: On Writes a very short brief", "Off Neither the agent nor you can start it, though Claude Code still lists it.", "Press for Off: from the next use, in open sessions too."],
                "setting": ["Never The agent takes every step it can", "Now: Adaptive The agent merges small, tested changes",
                            "Always You take each merge", "Press for Always: from your next message, in open sessions too."],
                "part": ["Its 2 pieces stop. Protect your approvals, a protection, stays on.", "Press for Off: 1 piece from the next use and 1 from your next message, in open sessions too."],
                "skill": ["Project files, Issues and Cloud sessions stop too."],
                "fixed": ["it carries the guides"],
                "all": ["Press to disable them:", "Protect My KB, Protect your approvals and Personal data in pushes are protections and stay on"]}.items():
            for phrase in phrases:
                self.assertIn(phrase, report[name], name)
        self.assertEqual(report["away"], "")

    def test_a_skill_that_comes_back_counts_from_the_next_message(self) -> None:
        # An open session was told to do without it, and hears of the change with the user's message.
        switches.turn(self.root, "skills/pages/SKILL.md", is_on=False)
        report = self.report("""
            await rest('[data-switch="skills/pages/SKILL.md"]');
            report.card = card();
            await press('[data-switch="skills/pages/SKILL.md"]');
            report.toast = toast();""", "#human-agent-interaction")
        self.assertIn("Press for On: from your next message, in open sessions too.", report["card"])
        self.assertEqual(report["toast"], "Enabled Pages, from your next message.")

    def test_the_first_tap_of_a_finger_opens_the_card_and_the_next_changes_the_choice(self) -> None:
        report = self.report("""
            const touch = async selector => {
              seen(selector).dispatchEvent(new frame.contentWindow.PointerEvent("pointerdown", {bubbles: true, pointerType: "touch"}));
              await press(selector);
              return {card: card(), toast: toast()};
            };
            const option = '[data-setting="manual_steps"]';
            report.steps = [await touch(option), await touch(option), await touch('[data-switch="part:chat"]'), await touch("h2")];""", "#human-agent-interaction")
        first, second, other_control, elsewhere = report["steps"]
        self.assertIn("Tap again for Always: from your next message", first["card"])
        self.assertEqual(first["toast"], "")
        self.assertIn("Now: Always", second["card"])
        self.assertEqual(second["toast"], "Set Manual steps to Always, from your next message.")
        self.assertIn("Gives you the result and your next step", other_control["card"])
        self.assertEqual(elsewhere["card"], "")
        self.assertEqual(self.config, {"settings": {"manual_steps": "always"}})

    def test_a_layer_goes_off_from_the_stack_and_undo_brings_it_back(self) -> None:
        report = self.report("""
            await press('[data-switch="layer:git"]');
            Object.assign(report, {toast: toast(), isOff: isOn("layer:git"), exceptions: wordsOf("#layer-issue-tracking-and-git .exceptions"), address: address()});
            await press("#undo");
            Object.assign(report, {undone: toast(), isBack: isOn("layer:git"), lead: wordsOf("#lead")});
            await press("#redo");
            report.redone = isOn("layer:git");""")
        self.assertEqual(report, {
            "toast": "Disabled Issue tracking and Git, in full from the next session. Personal data in pushes stays on.", "isOff": "false",
            "exceptions": "1 on", "address": "/architecture#layers", "undone": "Undone: Disabled Issue tracking and Git", "isBack": "true", "lead": "",
            "redone": "false"})
        self.assertEqual(self.config, {"settings": {"layer:git": "off"}})

    def test_the_two_buttons_change_all_of_kulmine_and_tell_what_keeps_its_state(self) -> None:
        switches.turn(self.root, "rules/git.md", is_on=False)
        report = self.report("""
            const states = () => ["off", "on"].map(act => seen(`[data-all="${act}"]`).getAttribute("aria-disabled"));
            await press('[data-all="off"]');
            Object.assign(report, {off: toast(), whileOff: states()});
            await press('[data-all="on"]');
            Object.assign(report, {on: toast(), whileMixed: states(), lead: wordsOf("#lead")});
            await press('[data-all="on"]');
            Object.assign(report, {again: toast(), whileOn: states()});""")
        self.assertEqual(report, {
            "off": "Disabled all of kulmine, in full from the next session. Protect My KB, Protect your approvals and Personal data in pushes stay on.",
            "whileOff": ["true", None], "on": "Enabled all of kulmine, in full from the next session. Commits stays off, as before.",
            "whileMixed": [None, None], "lead": "Off in shop: Commits.", "again": "Enabled all of kulmine, from your next message.", "whileOn": [None, "true"]})
        self.assertEqual(self.config, {})

    def test_a_press_on_the_option_of_a_part_goes_to_the_next(self) -> None:
        report = self.report("""
            report.presses = [];
            for (let count = 0; count < 3; count += 1) {
              await press('[data-setting="manual_steps"]');
              report.presses.push([wordsOf('[data-setting="manual_steps"]'), toast()]);
            }""", "#human-agent-interaction")
        self.assertEqual(report["presses"], [[option, f"Set Manual steps to {option}, from your next message."] for option in ("Always", "Never", "Adaptive")])
        self.assertEqual(self.config, {})

    def test_a_refused_change_leaves_the_switch_as_it_was(self) -> None:
        self.is_app_failing = True
        report = self.report("""
            await press('[data-switch="part:chat"]');
            Object.assign(report, {isOn: isOn("part:chat"), toast: toast(), undo: seen("#undo").disabled});""", "#human-agent-interaction")
        self.assertEqual((report["isOn"], report["undo"]), ("true", True))
        self.assertIn("Not saved.", report["toast"])

    def test_a_locked_switch_says_the_reason_and_changes_nothing(self) -> None:
        with mock.patch.dict(os.environ, {"KULMINE_STYLE": "off"}):
            report = self.report("""
                await press('[data-switch="rules/writing.md"]');
                Object.assign(report, {isOn: isOn("rules/writing.md"), card: card()});""", "#human-agent-interaction")
        self.assertEqual(report["isOn"], "false")
        self.assertIn("the environment variable KULMINE_STYLE is off", report["card"])
        self.assertEqual(self.config, {})

    def test_an_unreadable_configuration_shows_its_reason(self) -> None:
        (self.root / ".kulmine").mkdir()
        (self.root / ".kulmine" / "config.json").write_text("{")
        report = self.report("""Object.assign(report, {lead: wordsOf("#lead"), all: seen('[data-all="off"]').getAttribute("aria-disabled")});""")
        self.assertIn("kulmine can't read", report["lead"])
        self.assertEqual(report["all"], "true")

    def test_the_flow_and_the_rules_have_the_switches_too(self) -> None:
        self.assertEqual(self.report("""
            await press('#session [data-switch="hooks/chat/limit_questions.py"]');
            report.flow = toast();
            frame.contentWindow.location.hash = "#rules";
            await settled();
            await press('#rules [data-switch="part:schedules"]');
            report.rules = toast();""", "#flow/before-a-tool"),
                         {"flow": "Disabled Limit the questions, at once.", "rules": "Disabled Scheduled tasks, at once."})


@unittest.skipUnless(browser(), "a headless Chrome shows the screen")
class PartsToSetUp(Screen):
    def test_the_setup_starts_from_the_next_step_and_lists_every_part(self) -> None:
        report = self.report("""
            await press("#views button:last-child");
            Object.assign(report, {address: address(), steps: wordsOf("#n-steps"), text: wordsOf("#setup-list"), hasSwitches: Boolean(seen("[data-all]"))});""")
        self.assertEqual((report["address"], report["steps"], report["hasSwitches"]), ("/architecture#setup", "3", False))
        places = [report["text"].index(words) for words in ("3 steps left", "Project In git", "Personal On this computer")]
        self.assertEqual(places, sorted(places))
        self.assertIn("or type /kulmine:config project in Claude Code", report["text"])
        for part in setup.snapshot(setup.Project(self.root))["parts"]:
            self.assertEqual(part["name"] in report["text"], part["status"] != setup.NOT_NEEDED, part["name"])

    def test_the_addresses_of_the_settings_screen_lead_to_their_places(self) -> None:
        for old_address, address, words in (("?setup", "/architecture#setup", "3 steps left"),
                                            ("?setup#languages", "/architecture#setup/languages", "Change the languages"),
                                            ("?setup#telemetry", "/architecture#setup/telemetry", "3 steps left"),
                                            ("?setup#commits", "/architecture#issue-tracking-and-git", "Commits"),
                                            ("?setup#manual_steps", "/architecture#human-agent-interaction", "Manual steps")):
            with self.subTest(old_address):
                report = self.report("""Object.assign(report, {address: address(), text: wordsOf("#stage"), focus: frame.contentDocument.activeElement.getAttribute("aria-label")});""",
                                     old_address)
                self.assertEqual(report["address"], address)
                self.assertIn(words, report["text"])
        self.assertEqual(report["focus"], "Manual steps: Adaptive")

    def test_a_skipped_step_comes_back_with_undo(self) -> None:
        report = self.report("""
            const hasStep = () => Boolean(seen(".next-step"));
            await press("[data-skip]");
            Object.assign(report, {toast: toast(), hasStep: hasStep()});
            await press("#undo");
            report.isBack = hasStep();""", "#setup")
        self.assertEqual(report, {"toast": "Skipped Project files for everyone on the project", "hasStep": False, "isBack": True})
        self.assertEqual(self.setup_requests, [("/api/setup/skip", {"name": "project", "is_skipped": True}), ("/api/setup/restore", {"change": "c1"})])

    def test_a_form_takes_the_place_of_the_list_until_the_user_ends_it_or_goes_back(self) -> None:
        report = self.report("""
            Object.assign(report, {title: wordsOf("#setup h1"), hasList: Boolean(seen(".setup-row"))});
            await press("#setup-back");
            Object.assign(report, {backAddress: address(), isBack: Boolean(seen(".setup-row"))});
            await press('.setup-row a[href$="#setup/languages"]');
            report.reopened = wordsOf("#setup h1");
            await press("#setup [type=submit]");
            Object.assign(report, {address: address(), toast: toast(), isUndoOff: seen("#undo").disabled});""", "#setup/languages")
        self.assertEqual(report, {"title": "Change the languages", "hasList": False, "backAddress": "/architecture#setup", "isBack": True,
                                  "reopened": "Change the languages", "address": "/architecture#setup", "toast": "Changed the languages", "isUndoOff": False})


if __name__ == "__main__":
    unittest.main()
