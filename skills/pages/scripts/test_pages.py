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
            self.assertEqual(p, Path(d) / ".kulmine/pages/interview/export-annotations.html")
            self.assertTrue(p.parent.is_dir())
            self.assertFalse((Path(d) / ".kulmine/pages/.gitignore").exists())

    def test_tracker_ignores_working_copies(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".kulmine").mkdir()
            (Path(d) / ".kulmine/config.json").write_text('{"tracker": {"kind": "linear", "team": "ENG"}}')
            pages.page_path(Path(d), "plan", "x")
            self.assertEqual((Path(d) / ".kulmine/pages/.gitignore").read_text(), "*\n")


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

    def test_component_goes_before_body_end_without_placeholder(self):
        stamped = pages.stamp(self.page(), COMPONENT)
        self.assertEqual(stamped.count("kulmine:component:start"), 1)
        self.assertLess(stamped.index("v2"), stamped.index("</body>"))
