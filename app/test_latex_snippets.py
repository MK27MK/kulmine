"""The LaTeX snippets of the note editor, run by Node.js without a browser. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
SNIPPETS = r"""[
  {trigger: "mk", replacement: "$$0$", options: "tA"},
  {trigger: "dm", replacement: "$$\n$0\n$$", options: "tAw"},
  {trigger: "beg", replacement: "\\begin{$0}\n$1\n\\end{$0}", options: "mA"},
  {trigger: "sum", replacement: "\\sum_{${0:i}=1}^{${1:n}} $2", options: "mA"},
  {trigger: "sq", replacement: "\\sqrt{ $0 }$1", options: "m"},
  {trigger: "([A-Za-z])(\\d)", replacement: "[[0]]_{[[1]]}", options: "rmA", priority: -1},
  {trigger: /(?<=\S.*)(${GREEK})/, replacement: "\\[[0]]", options: "mA"},
  {trigger: /iden(\d)/, replacement: match => "I".repeat(Number(match[1])), options: "mA"},
  {trigger: "U", replacement: "\\underbrace{${VISUAL}}_{$0}", options: "mA"},
  {trigger: "ee", replacement: "low", options: "tA", priority: -1}, {trigger: "ee", replacement: "high", options: "tA", priority: 1},
]"""
# The cursor is `|` in each text, before and after; `‹…›` marks a selection.
HARNESS = r"""
import {enlargedBrackets, exitFrom, expansionAt, fractionAt, matrixAt, placeAt, snippetsOf} from "%(module)s";
const snippets = snippetsOf(%(snippets)s, {"${GREEK}": "alpha|beta"});
const read = marked => {
  const from = marked.search(/[|‹]/), text = marked.replace(/[|‹›]/g, "");
  return {text, from, to: marked.includes("›") ? marked.indexOf("›") - 1 : from};
};
const shown = (text, expansion) => {
  if (!expansion) return null;
  const {from, to, insert, stops} = expansion, changed = text.slice(0, from) + insert + text.slice(to);
  const marks = (stops[0] || [{from: from + insert.length, to: from + insert.length}]).flatMap(range => [[range.from, "|"], ...(range.to > range.from ? [[range.to, "|"]] : [])]);
  return marks.sort((markLeft, markRight) => markRight[0] - markLeft[0]).reduce((marked, [at, mark]) => marked.slice(0, at) + mark + marked.slice(at), changed);
};
const act = {
  type: (marked, typed) => { const state = read(marked); return shown(state.text, expansionAt(snippets, {...state, typed})); },
  tab: marked => { const state = read(marked); return shown(state.text, expansionAt(snippets, state)); },
  divide: marked => { const {text, from, to} = read(marked); return shown(text, fractionAt(text, from, to)); },
  exit: marked => { const {text, from} = read(marked), exit = exitFrom(text, from); return exit === null ? null : text.slice(0, exit) + "|" + text.slice(exit); },
  place: marked => { const {text, from} = read(marked); return placeAt(text, from).kind; },
  matrix: marked => { const {text, from} = read(marked); return matrixAt(text, from); },
  enlarge: marked => { const {text, from} = read(marked);
    return enlargedBrackets(text, from).reverse().reduce((enlarged, change) => enlarged.slice(0, change.from) + change.insert + enlarged.slice(change.from), text); },
};
console.log(JSON.stringify(%(steps)s.map(([name, ...parameters]) => act[name](...parameters))));
"""


@unittest.skipUnless(NODE, "Node.js runs the editor's JavaScript")
class Snippets(unittest.TestCase):
    def check(self, *cases: tuple[list[str], str | None]) -> None:
        """Each case is a step, `[action, text with the cursor, typed character]`, and the text it leaves."""
        script = HARNESS % {"module": (HERE / "latex_snippets.js").as_uri(), "snippets": SNIPPETS,
                            "steps": json.dumps([step for step, _ in cases])}
        node_process = subprocess.run([str(NODE), "--input-type=module", "-e", script], capture_output=True, text=True,
                                   timeout=60)
        self.assertEqual(node_process.returncode, 0, node_process.stderr)
        for (step, expected), actual in zip(cases, json.loads(node_process.stdout)):
            self.assertEqual(actual, expected, step)

    def test_the_place_of_the_cursor(self) -> None:
        self.check((["place", "plain | text"], "text"), (["place", "so $a|$ is"], "inline"), (["place", "so $|$ is"], "inline"),
                   (["place", "$$\na|\n$$"], "display"), (["place", "$$|$$"], "display"), (["place", "$a$ then |"], "text"),
                   (["place", "$$\na\n$$\nthen |"], "text"), (["place", "it costs $5 and |10"], "text"),
                   (["place", "from $5 to |$10"], "text"), (["place", "`$a|$`"], "code"), (["place", "```\n$a|$\n```"], "code"),
                   (["place", "```\ncode\n```\n$a|$"], "inline"), (["place", r"$a \text{for |all}$"], "text"),
                   (["place", r"$a \text{for all} b|$"], "inline"), (["place", r"price \$5 $a|$"], "inline"))

    def test_a_trigger_expands_where_its_options_say(self) -> None:
        self.check((["type", "m|", "k"], "$|$"), (["type", "$m|$", "k"], None), (["type", "d|", "m"], "$$\n|\n$$"),
                   (["type", "wisd|", "m"], None), (["type", "$be|$", "g"], "$\\begin{|}\n\n\\end{|}$"),
                   (["type", "e|", "e"], "high|"), (["type", "$s|$", "q"], None), (["tab", "$sq|$"], r"$\sqrt{ | }$"))

    def test_places_with_a_word_and_places_written_twice(self) -> None:
        self.check((["type", "$$\nsu|\n$$", "m"], "$$\n\\sum_{|i|=1}^{n} \n$$"),
                   (["type", "$su|$", "m"], r"$\sum_{|i|=1}^{n}$"))

    def test_patterns_functions_and_selections(self) -> None:
        self.check((["type", "$x|$", "2"], "$x_{2}|$"), (["type", "$a + alph|$", "a"], r"$a + \alpha|$"),
                   (["type", "$iden|$", "3"], "$III|$"), (["type", "$‹a+b›$", "U"], r"$\underbrace{a+b}_{|}$"),
                   (["type", r"$\pu{m|}$", "2"], None))

    def test_a_slash_makes_a_fraction_of_the_term_before_it(self) -> None:
        self.check((["divide", "$a|$"], r"$\frac{a}{|}$"), (["divide", "$c + (a+b)|$"], r"$c + \frac{a+b}{|}$"),
                   (["divide", r"$2\alpha x|$"], r"$\frac{2\alpha x}{|}$"), (["divide", "$|$"], None), (["divide", "a|"], None),
                   (["divide", "$e^{a|}$"], None), (["divide", "$‹a + b›$"], r"$\frac{a + b}{|}$"))

    def test_brackets_grow_around_a_tall_symbol_alone(self) -> None:
        self.check((["enlarge", r"$(\frac{a}{b}|) + (c)$"], r"$\left(\frac{a}{b}\right) + (c)$"),
                   (["enlarge", r"$\left(\frac{a}{b}|\right)$"], r"$\left(\frac{a}{b}\right)$"))

    def test_the_way_out_of_brackets_and_of_the_math(self) -> None:
        self.check((["exit", "$(a|)$ b"], "$(a)|$ b"), (["exit", "$(a)|$ b"], "$(a)$| b"), (["exit", "$a|b$"], None),
                   (["exit", "$$\na|\n$$\nnext"], "$$\na\n$$\n|next"), (["exit", "words|"], None),
                   (["matrix", "$$\n\\begin{pmatrix}\na|\n\\end{pmatrix}\n$$"], "pmatrix"), (["matrix", "$$\na|\n$$"], ""))


if __name__ == "__main__":
    unittest.main()
