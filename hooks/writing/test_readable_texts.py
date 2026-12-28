#!/usr/bin/env python3
"""The texts for a person that `readable_texts.py` finds in JSON files, code strings and HTML attributes, and the writing
check on them. Run with `python3 -I -m unittest discover -s hooks/writing`."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_written_text import problems  # noqa: E402
from readable_texts import readable_texts  # noqa: E402

KNOWN = "what the user knows"


class ReadableTexts(unittest.TestCase):
    def assert_flagged(self, file_path: str, source: str) -> None:
        self.assertTrue(problems(file_path, source), source)

    def assert_passes(self, file_path: str, source: str) -> None:
        self.assertEqual(problems(file_path, source), [], source)

    def test_a_description_in_a_json_file_is_flagged(self) -> None:
        self.assert_flagged("/p/map.json", json.dumps({"says": "What your project's own files tell the agent."}))
        self.assert_flagged("/p/map.json", json.dumps({"layers": [{"summary": "Rules \u2014 for every file."}]}))

    def test_json_keys_commands_and_quoted_words_pass(self) -> None:
        for entry in ({"what the user knows": 1}, {"kind": "what"}, {"command": "echo what the user knows"},
                      {"path": "docs/what-it-is.md"}, {"query": "Show me what the cache holds"},
                      {"says": "What does the cache hold?"}, {"says": 'Write "the mechanism", not "how it works".'}):
            self.assert_passes("/p/map.json", json.dumps(entry))

    def test_a_label_in_a_code_string_is_flagged(self) -> None:
        for source in ("label = \"{}\"", "raise Invalid(f'{} is gone: {{name}}')", "hint = ('Read '\n        '{}')"):
            self.assert_flagged("/p/app.py", source.format(KNOWN))
        for source in ("toast('%s');", "button.dataset.tip = \"%s\";", "const hint = 'Read ' +\n  '%s';",
                       "box.innerHTML = `<p class=\"hint\">Read %s</p>`;", "const card = `<b>${isNew ? \"%s\" : \"\"}</b>`;",
                       "box.innerHTML = `<button aria-label=\"%s\"></button>`;", "const divided = total / 2, hint = '%s';"):
            self.assert_flagged("/p/app.js", source % KNOWN)
        self.assert_flagged("/p/App.tsx", f"return <p>Shows {KNOWN}</p>;")

    def test_an_em_dash_in_a_code_string_is_flagged(self) -> None:
        self.assert_flagged("/p/app.py", "label = 'fast \u2014 cheap'")
        self.assert_passes("/p/app.js", "const isEmpty = text === '\u2014';")

    def test_technical_strings_pass(self) -> None:
        for source in (f'def read():\n    """Return {KNOWN}."""\n', f'"""The module on {KNOWN}."""\n',
                       'PATTERN = re.compile(r"\\bwhat the (user|agent)\\b")', "run(['git', 'log', '--what', 'it'])",
                       "words = set('how it what the'.split())", "key = 'what'"):
            self.assert_passes("/p/app.py", source)
        for source in ("const row = list.querySelector('.what > .the');", "import {what} from '/what.js';",
                       "const isHow = /what the 'user/.test(line), sign = '';", "// Here it's\nconst key = 'what';",
                       "style.textContent = `.what { color: red; } /* the colour of what it marks */`;"):
            self.assert_passes("/p/app.js", source)

    def test_the_strings_of_a_test_are_its_material(self) -> None:
        for file_path in ("/p/app/test_page.py", "/p/evals/case.json", "/p/src/page.test.ts"):
            self.assertEqual(readable_texts(file_path, json.dumps({"says": f"Read {KNOWN}."})), [])

    def test_the_attributes_and_the_scripts_of_a_page_are_read(self) -> None:
        self.assert_flagged("/p/a.html", f'<button aria-label="Show {KNOWN}"></button>')
        page = f"<p>Notes</p><script>const hint = 'Show {KNOWN}';</script>"
        self.assertEqual(readable_texts("/p/a.html", page), [f"Show {KNOWN}"])

    def test_an_edit_that_starts_inside_a_string_is_read_in_its_file(self) -> None:
        docstring = f'def read():\n    """The user\'s notes, {KNOWN},\n    and the agent\'s."""\n'
        middle_of_docstring = f"'s notes, {KNOWN},\n    and the agent'"
        self.assertEqual(problems("/p/app.py", middle_of_docstring, file_text=docstring), [])
        file_with_tip = f'tip = "Show {KNOWN}"\n'
        self.assertTrue(problems("/p/app.py", KNOWN, file_text=file_with_tip))

    def test_a_phrase_the_replaced_text_had_passes(self) -> None:
        self.assertEqual(problems("/p/app.js", f"toast('Shows {KNOWN} now');", f"toast('Shows {KNOWN}');"), [])

    def test_the_map_of_a_plugin_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            map_file = Path(folder, "map.json")
            map_file.write_text(json.dumps({"parts": [{"file": "hooks/a.py", "says": "Finds the notes of your KB."}]}))
            self.assertEqual(readable_texts(str(map_file), map_file.read_text()), ["Finds the notes of your KB."])


if __name__ == "__main__":
    unittest.main()
