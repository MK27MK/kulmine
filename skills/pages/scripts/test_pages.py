import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import pages

COMPONENT = "<!-- kulmine:component:start -->\n<script>v2</script>\n<!-- kulmine:component:end -->\n"


class InlineTest(unittest.TestCase):
    def test_replaces_placeholder(self):
        out = pages.inline("<title>T</title>\n<!-- kulmine:component -->\n<script>page</script>", COMPONENT)
        self.assertIn("<script>v2</script>", out)
        self.assertNotIn(pages.PLACEHOLDER, out)
        self.assertLess(out.index("v2"), out.index("page"))

    def test_updates_existing_block_once(self):
        old = "<p>a</p>\n<!-- kulmine:component:start -->\n<script>v1</script>\n<!-- kulmine:component:end -->\n<p>b</p>"
        out = pages.inline(old, COMPONENT)
        self.assertEqual(out.count("kulmine:component:start"), 1)
        self.assertIn("v2", out)
        self.assertNotIn("v1", out)
        self.assertTrue(out.endswith("<p>b</p>"))

    def test_idempotent(self):
        once = pages.inline("<!-- kulmine:component -->", COMPONENT)
        self.assertEqual(pages.inline(once, COMPONENT), once)

    def test_missing_placeholder_is_an_error(self):
        with self.assertRaises(ValueError):
            pages.inline("<p>nothing</p>", COMPONENT)

    def test_real_component_has_markers(self):
        text = pages.COMPONENT.read_text(encoding="utf-8")
        self.assertTrue(pages.BLOCK.fullmatch(text.strip()), "component.html must be a single start/end block")


class PathTest(unittest.TestCase):
    def test_path_is_slugged_and_created(self):
        with tempfile.TemporaryDirectory() as d:
            p = pages.page_path(Path(d), "Interview", "Export annotations!")
            self.assertEqual(p, Path(d) / ".kulmine/local/interview/export-annotations.html")
            self.assertTrue(p.parent.is_dir())

    def test_tracker_ignores_working_copies(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"tracker": {"kind": "linear", "team": "ENG"}}')
            page = pages.page_path(Path(d), "plan", "x")
            self.assertEqual(page, Path(d) / ".kulmine/pages/plan/x.html")
            self.assertEqual((Path(d) / ".kulmine/pages/.gitignore").read_text(), "*\n")

    def test_git_ignores_a_new_page_without_a_tracker_and_keeps_the_pages_it_tracks(self):
        with tempfile.TemporaryDirectory() as folder:
            shop = Path(folder)
            subprocess.run(["git", "init", "-q", folder], check=True)
            tracked_page = shop / ".kulmine/pages/plan/checkout.html"
            tracked_page.parent.mkdir(parents=True)
            tracked_page.write_text("<p>Pay by card</p>")
            pages.page_path(shop, "report", "sales").write_text("<p>Five teapots</p>")
            self.assertEqual(pages.page_path(shop, "plan", "checkout"), tracked_page)
            status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=shop, check=True,
                                    capture_output=True, text=True).stdout
            self.assertEqual(status, "?? .kulmine/pages/plan/checkout.html\n")

    def test_a_page_keeps_its_place_when_the_project_gets_a_tracker(self):
        with tempfile.TemporaryDirectory() as folder:
            shop = Path(folder)
            page = pages.page_path(shop, "plan", "checkout")
            page.write_text("<p>Pay by card</p>")
            (shop / ".kulmine/config.json").write_text('{"tracker": {"kind": "linear", "team": "SHOP"}}')
            self.assertEqual(pages.page_path(shop, "plan", "checkout"), page)
            self.assertEqual(pages.page_path(shop, "plan", "refunds"), shop / ".kulmine/pages/plan/refunds.html")


class ConfigTest(unittest.TestCase):
    def test_defaults_without_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(pages.config(Path(d)), {"language": {"tracker": "en", "work": "en", "chat": "adaptive"},
                                                     "tracker": None})

    def test_file_overrides_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"language": {"chat": "it"}}')
            self.assertEqual(pages.config(Path(d))["language"], {"tracker": "en", "work": "en", "chat": "it"})

    def test_a_folder_without_the_file_takes_the_one_above(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"language": {"chat": "it"}}')
            clone = Path(d) / "clone"
            (clone / ".kulmine").mkdir(parents=True)
            self.assertEqual(pages.config(clone)["language"]["chat"], "it")

    def test_old_string_language_sets_tracker_and_work(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"language": "it"}')
            self.assertEqual(pages.config(Path(d))["language"], {"tracker": "it", "work": "it", "chat": "adaptive"})

    def test_unknown_language_key_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"language": {"issues": "it"}}')
            with self.assertRaises(ValueError):
                pages.config(Path(d))

    def test_incomplete_tracker_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"tracker": {"kind": "linear"}}')
            with self.assertRaises(ValueError):
                pages.config(Path(d))


if __name__ == "__main__":
    unittest.main()


PAGE = """<html><body>
<section id="result" data-k-section><h2>Result <em>now</em></h2><p>{result}</p></section>
<section id="steps" data-k-section><h2>Steps</h2><p>one</p>
  <div id="detail" data-k-section><h3>Detail</h3><p>{detail}</p></div>
  <script>const changesEveryTime = {noise};</script>
</section>
{extra}
</body></html>"""


def revisions(html: str) -> dict:
    found = pages.REVISIONS.search(html)
    assert found
    return pages.json.loads(found.group(1))


class StampTest(unittest.TestCase):
    def page(self, result="a", detail="d", noise=1, extra=""):
        return PAGE.format(result=result, detail=detail, noise=noise, extra=extra)

    def test_first_stamp_is_version_one_with_titles(self):
        stamped = pages.stamp(self.page(), COMPONENT)
        state = revisions(stamped)
        self.assertEqual(state["version"], 1)
        self.assertEqual(list(state["sections"]), ["result", "steps", "detail"])
        self.assertEqual(state["sections"]["result"]["title"], "Result now")
        self.assertTrue(all(s["rev"] == 1 for s in state["sections"].values()))
        self.assertLess(stamped.index("kulmine-revisions"), stamped.index("v2"))

    def test_unchanged_page_keeps_its_version(self):
        once = pages.stamp(self.page(), COMPONENT)
        self.assertEqual(pages.stamp(once, COMPONENT), once)

    def test_only_the_changed_section_gets_the_new_version(self):
        once = pages.stamp(self.page(), COMPONENT)
        twice = pages.stamp(once.replace("<p>d</p>", "<p>new detail</p>"), COMPONENT)
        state = revisions(twice)
        self.assertEqual(state["version"], 2)
        self.assertEqual({k: s["rev"] for k, s in state["sections"].items()}, {"result": 1, "steps": 1, "detail": 2})

    def test_script_changes_are_not_news(self):
        once = pages.stamp(self.page(noise=1), COMPONENT)
        self.assertEqual(revisions(pages.stamp(once.replace("= 1;", "= 2;"), COMPONENT))["version"], 1)

    def test_added_and_removed_sections(self):
        once = pages.stamp(self.page(), COMPONENT)
        added = '<section id="next" data-k-section><h2>Next</h2></section>'
        twice = pages.stamp(once.replace("</body>", added + "</body>", 1), COMPONENT)
        self.assertEqual(revisions(twice)["sections"]["next"]["rev"], 2)
        start = twice.index('<section id="result"')
        thrice = pages.stamp(twice[:start] + twice[twice.index("</section>", start) + 10:], COMPONENT)
        state = revisions(thrice)
        self.assertEqual(state["version"], 3)
        self.assertEqual(state["removed"], [{"id": "result", "title": "Result now", "rev": 3}])

    def test_a_change_is_tracked_at_the_leaf_block_with_the_words_it_added(self):
        cards = ('<section id="traps" data-k-section><h2>Traps</h2>'
                 '<div class="card"><b>Correlation</b>Measure it on P&amp;L.</div>'
                 '<div class="card"><b>Leverage</b>Sharpe ignores it.</div></section>')
        stamped_page = pages.stamp(self.page(extra=cards), COMPONENT)
        page_with_example = pages.stamp(stamped_page.replace(
            "on P&amp;L.</div>", "on P&amp;L. Two setups on \\(\\rho\\) days.</div>"), COMPONENT)
        blocks = revisions(page_with_example)["sections"]["traps"]["blocks"]
        self.assertEqual([(block["rev"], block["added"]) for block in blocks],
                         [(1, []), (2, ["Two setups on \\(\\rho\\) days."]), (1, [])])
        self.assertEqual(blocks[1]["text"], "CorrelationMeasure it on P&L. Two setups on \\(\\rho\\) days.")
        page_with_tip = pages.stamp(page_with_example.replace(
            "Sharpe ignores it.</div></section>", "Sharpe ignores it.</div><p>A new tip.</p></section>"), COMPONENT)
        self.assertEqual(revisions(page_with_tip)["sections"]["traps"]["blocks"][-1]["added"], ["A new tip."])

    def test_leaf_blocks_follow_the_browser_tree(self):
        page = ('<html><body><section id="list" data-k-section><h2>List</h2><ul><li>one<li>two</ul>'
                '<p>open<div>block</div><div data-k-reply><p>drawn by the component</p></div></section></body></html>')
        texts = [block["text"] for block in pages.sections(page)["list"]["blocks"]]
        self.assertEqual(texts, ["List", "one", "two", "open", "block"])

    def test_a_page_stamped_before_blocks_marks_the_section_alone(self):
        stamped_page = pages.stamp(self.page(), COMPONENT)
        state = revisions(stamped_page)
        for section in state["sections"].values():
            del section["blocks"]
        page_without_blocks = pages.REVISIONS.sub(lambda _: '<script type="application/json" id="kulmine-revisions">'
                                                  + pages.json.dumps(state) + "</script>\n", stamped_page)
        revised_state = revisions(pages.stamp(page_without_blocks.replace("<p>d</p>", "<p>new detail</p>"), COMPONENT))
        self.assertEqual(revised_state["sections"]["detail"]["rev"], 2)
        self.assertEqual({block["rev"] for block in revised_state["sections"]["detail"]["blocks"]}, {1})

    def test_component_goes_before_body_end_without_placeholder(self):
        stamped = pages.stamp(self.page(), COMPONENT)
        self.assertEqual(stamped.count("kulmine:component:start"), 1)
        self.assertLess(stamped.index("v2"), stamped.index("</body>"))


# The least of a browser the component needs to run in node: one element that answers every property and call with
# itself, except for the choices of the page, and a storage that outlives each page load.
BROWSER = """
const window = globalThis, location = { protocol: "file:" }, scrollY = 0, scrollTo = () => {}, setTimeout = run => run();
const stored = {}, texts = [];
const localStorage = { getItem: key => stored[key], setItem: (key, text) => { stored[key] = text; } };
let pick;
const document = new Proxy(() => {}, {
  get: (_, name) => ({
    value: "", [Symbol.toPrimitive]: () => "",
    querySelectorAll: selector => selector === "[data-k-id]" ? choices : document,
  })[name] ?? document,
  set: (_, name, assigned) => {
    if (name === "_pick") pick = assigned;
    if (name === "textContent") texts.push(assigned);
    return true;
  },
  apply: () => document,
});
"""
# Every round is one page load, its reply printed before the user picks the first option of each question.
ROUNDS = """
for (const questions of rounds) {
  eval(component);
  window.kulmine.interview(document, { questions });
  console.log(JSON.stringify(window.kulmine.compose("Reply")));
  questions.forEach(() => pick?.(0));
}
"""


def question(question_id: str, text: str, *options: str) -> dict:
    return {"id": question_id, "q": text, "opts": [{"t": option} for option in options]}


@unittest.skipUnless(shutil.which("node"), "node runs the component")
class ComponentTest(unittest.TestCase):
    def printed(self, constants: str, steps: str) -> list:
        """The JSON lines `steps` prints in a page that holds the component's code and `constants`."""
        component = re.search(r"<script data-kulmine>(.*?)</script>", pages.COMPONENT.read_text(encoding="utf-8"), re.S)
        script = f"{{ const component = {json.dumps(component.group(1))}, {constants}; {BROWSER} {steps} }}"
        completed = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True)
        return [json.loads(line) for line in completed.stdout.splitlines()]

    def opening_replies(self, *rounds: list[dict]) -> list[str]:
        return self.printed(f"choices = [], rounds = {json.dumps(rounds)}", ROUNDS)

    def test_an_option_may_hold_a_comma(self):
        for options, labels in (("Drop it|Leave it, for now", ["Drop it", "Leave it, for now"]),
                                ("Leave it, for now|", ["Leave it, for now"]), ("keep, drop", ["keep", "drop"])):
            with self.subTest(options):
                choice = f"{{ getAttribute: name => name === 'data-k-options' ? {json.dumps(options)} : 'draft', appendChild() {{}} }}"
                self.assertEqual(self.printed(f"choices = [{choice}]",
                                              "eval(component); console.log(JSON.stringify(texts));"), [labels])

    def test_picked_options_that_hold_a_comma_read_as_separate(self):
        steps = ("eval(component); window.kulmine.put('pay', 'Ways to pay', ['Card, with Stripe', 'Transfer, for firms']);"
                 " console.log(JSON.stringify(window.kulmine.compose('Reply')));")
        self.assertEqual(self.printed("choices = []", steps),
                         ["Reply\n\n- Ways to pay: Card, with Stripe; Transfer, for firms"])

    def test_a_round_opens_with_the_answers_to_the_questions_it_repeats_alone(self):
        who = question("1", "Who joins?", "Anyone", "Customers")
        how = question("2", "How do we tell them?", "A text", "An email")
        late = question("1", "Who answers late?", "Goes last", "Leaves")
        how_by_voice = question("2", "How do we tell them?", "A call", "A voice message")
        how_in_several_ways = {**how, "multi": True}
        self.assertEqual(
            self.opening_replies([who, how], [late, how], [late, how_by_voice], [late, how_in_several_ways]),
            ["Reply\n\n(no choices)",
             "Reply\n\n- How do we tell them?: A text",
             "Reply\n\n- Who answers late?: Goes last",
             "Reply\n\n- Who answers late?: Goes last"])

    def test_the_same_question_on_two_subjects_keeps_two_answers(self):
        for field in ("area", "short", "topic"):
            with self.subTest(field):
                home, cart = ({**question(subject, "Which layout?", "One column", "Two columns"), field: subject}
                              for subject in ("Home", "Cart"))
                self.assertEqual(self.opening_replies([home], [home, cart])[-1].count("One column"), 1)
