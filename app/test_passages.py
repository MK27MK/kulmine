"""A formula and a chart kept from a page, read by a headless Chrome: a mark's quote, its anchor back to the passage and a note's
text. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_note_html import browser, report_of  # noqa: E402

FILE = "file:///shop/.kulmine/pages/plan/index.html"


def katex(mathml: str, *drawn_symbols: str) -> str:
    """A formula as KaTeX writes it: the MathML for screen readers, then the symbols from the bottom up."""
    return (f'<span class="katex"><span class="katex-mathml"><math><semantics><mrow>{mathml}</mrow><annotation encoding="application/x-tex">TeX</annotation>'
            f'</semantics></math></span><span class="katex-html" aria-hidden="true">{"".join(f"<span>{symbol}</span>" for symbol in drawn_symbols)}</span></span>')


RATIO = katex("<mi>S</mi><mo>=</mo><mfrac><mrow><mi>R</mi><mo>−</mo><msub><mi>R</mi><mi>f</mi></msub></mrow><mi>σ</mi></mfrac>",
              "S", "=", "σ", "R", "−", "R", "f", "\u200b")
SCREEN = """<!doctype html><meta charset="utf-8"><title>Plan</title><style>.katex-mathml { position: absolute; clip-path: inset(50%); }</style>
<body>BODY</body><pre id="report"></pre>
<script type="module">
import * as passages from "/passages.js";
import {noteFrom} from "/page_markdown.js";
const find = selector => document.querySelector(selector);
const passageOf = selector => passages.passageAt(find(selector));
const noteOf = selector => noteFrom(passageOf(selector), "FILE").text;
const selectionOver = (start, end) => {
  const range = document.createRange();
  range.setStart(start, 0);
  range.setEnd(end, end.length);
  getSelection().removeAllRanges();
  getSelection().addRange(range);
  return passages.selectedPassage();
};
const symbolsOf = selector => [...find(selector).querySelectorAll(".katex-html span")].map(symbol => symbol.firstChild);
const report = {};
STEPS
find("#report").textContent = JSON.stringify(report);
</script>"""


@unittest.skipUnless(browser(), "a headless Chrome reads the page")
class Passages(unittest.TestCase):
    def report(self, body: str, steps: str) -> dict:
        page = SCREEN.replace("BODY", body).replace("FILE", FILE).replace("STEPS", steps)
        script_by_path = {f"/{script.name}": ("text/javascript", script.read_bytes()) for script in HERE.glob("*.js")}
        return report_of({"/": ("text/html", page.encode()), **script_by_path})

    def test_a_mark_holds_a_formula_in_the_order_of_the_page(self) -> None:
        report = self.report(f"<p id=ratio>The ratio {RATIO} compares returns.</p>", """
            const passage = passageOf("#ratio");
            const mark = passages.describe(passage);
            Object.assign(report, {quote: mark.quote, isFound: passages.isSamePassage(passages.findPassages([mark])[0], passage)});""")
        self.assertEqual(report, {"quote": "The ratio S=(R−R_f)/σ compares returns.", "isFound": True})

    def test_a_mark_made_before_the_formulas_had_an_order_keeps_its_passage(self) -> None:
        report = self.report(f"<p id=ratio>{RATIO}</p><p id=other>Another line of text about returns.</p>", """
            const [found] = passages.findPassages([{kind: "paragraph", quote: "S=σR−Rf\u200b", section: "", nth: 0}]);
            const range = passages.rangeOf("σR−Rf", "", 0);
            Object.assign(report, {found: found?.anchor.id, range: range?.toString()});""")
        self.assertEqual(report, {"found": "ratio", "range": "σR−Rf"})

    def test_a_selected_formula_is_found_at_its_own_place(self) -> None:
        report = self.report(f"<p id=first>First {RATIO} here.</p><p id=second>Second {RATIO} there.</p>", """
            const symbols = symbolsOf("#second");
            const passage = selectionOver(symbols[0], symbols.at(-2));
            const mark = passages.describe(passage);
            const [found] = passages.findPassages([mark]);
            Object.assign(report, {quote: mark.quote, nth: mark.nth, place: found?.anchor.closest("p").id, isSame: passages.isSamePassage(found, passage)});
            const symbol = passages.describe(selectionOver(symbols[2], symbols[2]));
            Object.assign(report, {symbol: symbol.quote, symbolPlace: passages.findPassages([symbol])[0]?.anchor.closest("p").id});""")
        self.assertEqual(report, {"quote": "S=(R−R_f)/σ", "nth": 1, "place": "second", "isSame": True, "symbol": "σ", "symbolPlace": "second"})

    def test_a_selection_of_removed_words_alone_is_a_passage(self) -> None:
        report = self.report("<p>The <del class=k-gone><span>cart</span> <span>holds</span></del> <ins>basket keeps</ins> items.</p>", """
            const paragraph = find("p"), [cart, holds] = [...document.querySelectorAll("del span")].map(word => word.firstChild);
            const quoteOver = (start, startOffset, end, endOffset) => {
              getSelection().setBaseAndExtent(start, startOffset, end, endOffset);
              return passages.describe(passages.selectedPassage()).quote;
            };
            report.all = quoteOver(cart, 0, holds, 5);
            report.part = quoteOver(holds, 0, holds, 4);
            report.fromTheTextBefore = quoteOver(paragraph.firstChild, 4, holds, 5);
            report.withPresentWords = quoteOver(paragraph.firstChild, 0, holds, 5);""")
        self.assertEqual(report, {"all": "cart holds", "part": "hold", "fromTheTextBefore": "cart holds", "withPresentWords": "The"})

    def test_each_form_of_a_formula_reads_on_one_line(self) -> None:
        shown_by_mathml = {
            "<mfrac><mn>1</mn><mn>2</mn></mfrac><mi>x</mi>": "1/2 x",
            "<mi>x</mi><mo>=</mo><mfrac><msup><mi>a</mi><mn>2</mn></msup><mrow><mi>b</mi><mo>+</mo><mn>1</mn></mrow></mfrac>": "x=a^2/(b+1)",
            '<mover accent="true"><mi>β</mi><mo>^</mo></mover><mo>=</mo><munderover><mo>∑</mo><mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>n</mi></munderover>'
            "<msubsup><mi>x</mi><mi>i</mi><mn>2</mn></msubsup>": "β̂=∑_(i=1)^nx_i^2",
            "<mi>sin</mi><mo>\u2061</mo><mi>x</mi><mo>+</mo><msqrt><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></msqrt>": "sin x+√(x+1)",
            "<mroot><mi>y</mi><mn>3</mn></mroot>": "√(3&y)",
            '<mo>(</mo><mfrac linethickness="0px"><mi>n</mi><mi>k</mi></mfrac><mo>)</mo>': "(n¦k)",
            "<mo>[</mo><mtable><mtr><mtd><mi>a</mi></mtd><mtd><mi>b</mi></mtd></mtr><mtr><mtd><mi>c</mi></mtd><mtd><mi>d</mi></mtd></mtr></mtable><mo>]</mo>": "[a b; c d]",
            "<semantics><mi>y</mi><annotation>\\y</annotation></semantics>": "y",
        }
        body = "".join(f"<p><math>{mathml}</math></p>" for mathml in shown_by_mathml)
        report = self.report(body, """const {textOfFormula} = await import("/formula_text.js");
            report.formulas = [...document.querySelectorAll("math")].map(textOfFormula);""")
        self.assertEqual(report["formulas"], list(shown_by_mathml.values()))

    def test_a_note_links_each_chart_to_its_place_on_the_page(self) -> None:
        chart_by_link = {
            f"[Figure: Revenue by month]({FILE}#sales)": '<svg width="300" height="200" role="img" aria-label="Revenue by month"><rect width="9" height="90"/></svg>',
            f"[Figure]({FILE}#sales)": '<canvas width="300" height="200"></canvas>',
            f"[Figure: Costs \\[net\\]]({FILE}#sales)": '<div role="img" aria-label="Costs [net]" style="height: 200px"><span>90%</span></div>',
            f"[Figure: Returns]({FILE}#sales)": '<img alt="Returns" src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22/%3E" width="300" height="200">',
            "": '<svg width="16" height="16" aria-label="Icon"></svg><img alt="" src="line.png" width="300" height="200">',
        }
        for link, chart in chart_by_link.items():
            with self.subTest(chart=chart):
                report = self.report(f'<section id="sales"><h2>Sales</h2><p>Sales grew.</p>{chart}</section>', """report.note = noteOf("h2");""")
                self.assertEqual(report["note"].split("\n\n"), [part for part in ("Sales grew.", link, f"[Plan]({FILE})") if part])

    def test_a_chart_in_a_tab_out_of_view_stays_in_the_note(self) -> None:
        body = '<section id="sales"><h2>Sales</h2><div role="tabpanel" id="costs" style="display: none"><svg width="300" height="200"><title>Costs</title></svg></div></section>'
        self.assertIn(f"[Figure: Costs]({FILE}#costs)", self.report(body, """report.note = noteOf("h2");""")["note"])

    def test_a_link_to_a_place_on_the_page_opens_there(self) -> None:
        local_file = FILE.replace("/pages/", "/local/")
        for file, address in ((FILE, "/pages/plan/index.html#sales"), (local_file, "/pages/@local/plan/index.html#sales")):
            with self.subTest(file=file):
                self.assertEqual(self.opened(file), {"opened": address, "failure": "The browser blocks a web page from opening a local file."})

    def opened(self, file: str) -> dict:
        steps = """
            const {openAddress} = await import("/shared.js");
            window.fetch = async address => ({ok: true, json: async () => ({file: %s})});
            window.open = address => { report.opened = address; };
            await openAddress("%s#sales");
            report.failure = await openAddress("file:///elsewhere/a.html#sales").then(() => "", error => error.message);""" % (json.dumps(file), file)
        return self.report("<p>Text</p>", steps)


if __name__ == "__main__":
    unittest.main()
