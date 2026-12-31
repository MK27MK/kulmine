"""The HTML the web app draws for a markdown file: a headless Chrome runs `note_html.js`, the script that draws it, on hostile and
on broken HTML and reports the elements added to the page. Run with `python3 -m unittest`."""

from __future__ import annotations

import glob
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path

HERE = Path(__file__).resolve().parent
BROWSER_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome-headless-shell")
BROWSER_PATTERNS = ("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell", "~/.cache/ms-playwright/chromium_headless_shell-*/*/*headless*shell",
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium")

SCREEN = """<!doctype html><meta charset="utf-8"><button id="approve" data-act="approve">Approve</button><pre id="report"></pre>
<script type="module">
import {drawHtml} from "/note_html.js";
import {insertAt, sourceRange} from "/note_lines.js";
window.runs = [];
const samples = await (await fetch("/samples")).json(), images = [];
const options = {resolveImage: target => { images.push(target); return "/image.png"; }, drawMarkdown: () => [],
  describeLink: address => ({className: "k-md-link", attributes: {"data-href": address}})};
const reports = samples.map(text => {
  const root = drawHtml({text, from: 0, to: text.length}, options);
  document.body.append(root);
  const elements = [root, ...root.querySelectorAll("*")].map(element => ({tag: element.localName, namespace: element.namespaceURI,
    attributes: Object.fromEntries(element.getAttributeNames().map(name => [name, element.getAttribute(name)]))}));
  // The source of each text, as a comment on a selection finds it.
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), sources = [];
  while (walker.nextNode()) {
    const range = document.createRange();
    range.selectNodeContents(walker.currentNode);
    const place = sourceRange(range, root);
    if (place) sources.push([walker.currentNode.data, text.slice(place.from, place.to)]);
  }
  return {elements, sources, text: root.textContent};
});
// The same attack put on the page as it is written shows that the report would tell.
document.body.insertAdjacentHTML("beforeend", `<img src="x" onerror="runs.push('unsafe')">`);
// A handler of an image that fails to load runs after the drawing.
await new Promise(resolve => setTimeout(resolve, 300));
for (const summary of document.querySelectorAll("summary")) summary.click();
await new Promise(resolve => setTimeout(resolve, 100));
document.getElementById("report").textContent = JSON.stringify({reports, runs: window.runs, images, title: document.title,
  isApproveIntact: document.getElementById("approve").localName === "button" && document.querySelectorAll("[data-act]").length === 1});
</script>"""

# A drawn link is a `span` that a click handler of the app opens, so no `a` is among them.
DRAWN_TAGS = {"abbr", "b", "bdo", "blockquote", "br", "caption", "cite", "code", "dd", "details", "dfn", "div", "dl", "dt", "em", "figcaption", "figure", "hr", "i", "img",
              "kbd", "li", "mark", "ol", "p", "picture", "pre", "q", "rp", "rt", "ruby", "s", "samp", "small", "source", "span", "strong", "sub", "summary", "sup", "table",
              "tbody", "td", "tfoot", "th", "thead", "time", "tr", "u", "ul", "var", "wbr"}
DRAWN_ATTRIBUTES = {"abbr", "align", "alt", "aria-level", "border", "class", "colspan", "data-href", "datetime", "decoding", "dir", "height", "lang", "media", "nowrap", "open",
                    "role", "rowspan", "scope", "src", "srcset", "start", "style", "title", "type", "valign", "value", "width"}

ATTACKS = [
    "<script>runs.push(1)</script>", "<img src=x onerror=runs.push(2)>", "<img src=x onerror='runs.push(3)'//", "<svg onload=runs.push(4)>", "<svg><script>runs.push(5)</script></svg>",
    "<svg><p><style><!--</style><img src=x onerror=runs.push(6)>--></style></p></svg>", "<math><mi xlink:href='javascript:runs.push(7)'>x</mi></math>",
    "<math><mtext><table><mglyph><style><!--</style><img title=\"--&gt;&lt;img src=x onerror=runs.push(8)&gt;\">", "<iframe srcdoc='<script>parent.runs.push(9)</script>'></iframe>",
    "<iframe src=\"javascript:parent.runs.push(10)\">", "<object data='javascript:runs.push(11)'></object>", "<embed src='javascript:runs.push(12)'>",
    "<body onload=runs.push(13)>", "<details open ontoggle=runs.push(14)><summary>S</summary>T</details>", "<video><source onerror=runs.push(15)></video>",
    "<audio src=x onerror=runs.push(16)>", "<input autofocus onfocus=runs.push(17)>", "<select autofocus onfocus=runs.push(18)>", "<marquee onstart=runs.push(19)>m</marquee>",
    "<a href='javascript:runs.push(20)'>l</a>", "<a href=' &#x6A;avascript:runs.push(21)'>l</a>", "<a href='java\nscript:runs.push(22)'>l</a>", "<a href='java&Tab;script&colon;runs.push(23)'>l</a>",
    "<a href='\x01javascript:runs.push(24)'>l</a>", "<a href='data:text/html,<script>runs.push(25)</script>'>l</a>", "<a href='vbscript:x'>l</a>", "<a href='file:///etc/hosts'>l</a>",
    "<a href='http:/api/stop'>l</a>", "<form action='/api/stop' method=post><button data-act=approve>Approve</button></form>", "<button onclick=runs.push(26)>b</button>",
    "<p style='position:fixed;inset:0;background:red'>cover</p>", "<p class='ring k-gone' id=approve name=body data-act=approve role=button tabindex=0>p</p>",
    "<img name=getElementById src=x><img name=body src=x><form id=document><input name=cookie></form>", "<a id=runs></a><a id=runs name=push href=x>l</a>",
    "<style>*{display:none}</style>", "<style>@import '//x.example/a.css'", "<link rel=stylesheet href='//x.example/a.css'>", "<base href='//x.example/'>",
    "<meta http-equiv=refresh content='0;url=//x.example'>", "<title>stolen</title>", "<noscript><p title=\"</noscript><img src=x onerror=runs.push(27)>\">",
    "<template><img src=x onerror=runs.push(28)></template>", "<textarea></textarea><img src=x onerror=runs.push(29)>", "<xmp><img src=x onerror=runs.push(30)></xmp>",
    "<plaintext><img src=x onerror=runs.push(31)>", "<!--><img src=x onerror=runs.push(32)>-->", "<!--><script>runs.push(33)</script>", "<!-- --!><img src=x onerror=runs.push(34)>",
    "<![CDATA[<img src=x onerror=runs.push(35)>]]>", "<?xml <img src=x onerror=runs.push(36)> ?>", "<img src=\"x\" alt=\"`><img src=x onerror=runs.push(37)>\">",
    "<img alt='\"><script>runs.push(38)</script>' src=x>", "<p title='\"><img src=x onerror=runs.push(39)>'>t</p>", "<img src=x srcset='//x.example/a.png 2x' onerror=runs.push(40)>",
    "<picture><source srcset='javascript:runs.push(41)'><source srcset='ftp://x.example/a.png'><img src='//x.example/a.png'></picture>", "<img src='blob:x'><img src='javascript:runs.push(42)'>",
    "<p/onclick=runs.push(43)//id=approve>p</p>", "<scr<script>ipt>runs.push(44)</script>", "<x-kulmine onclick=runs.push(45)>x</x-kulmine>", "<is-land is=button>i</is-land>",
    "&lt;script&gt;runs.push(46)&lt;/script&gt;", "\ue0000\ue001<b>\ue0001\ue001</b>", "<b data-token=5 data-token=7>b</b>", "<table><tr><td><script>runs.push(47)</script></table>",
    "<ins class=k-came>i</ins><del class=k-gone>d</del>", "<a href=x target=_top download ping='//x.example' rel=opener>l</a>", "<p contenteditable draggable=true hidden inert popover>p</p>",
    "<image src=x onerror=runs.push(48)>", "<isindex action='javascript:runs.push(49)'>", "<slot name=x>s</slot>", "<dialog open>d</dialog>", "<area href='javascript:runs.push(50)'>",
]
BROKEN = ["<b><i>both</b> after</i>", "<table><tr><td>cell</table> after", "<p>one<p>two</div>", "<ul><li>a<li>b</ul></ul></ul>", "</p></p></b>text", "a < b and c > d", "<b", "<", "<b title='",
          "<p title=\"open>text", "<details><summary>s</details>t", "<table>loose<tr>row<td>cell</td></tr></table>", "<" * 500, "<b>" * 300 + "deep", "<!--", "<a href=", "<b =x>text</b>"]


def browser() -> str | None:
    """The path of a Chrome on this computer, None without one."""
    installed = [found for name in BROWSER_NAMES if (found := shutil.which(name))]
    return next(iter([*installed, *(match for pattern in BROWSER_PATTERNS for match in sorted(glob.glob(os.path.expanduser(pattern)))[-1:])]), None)


def report_of(content_by_path: dict[str, tuple[str, bytes]], answer: Callable[[str, dict], dict] | None = None) -> dict:
    """The JSON the page at `/` reports. `content_by_path` gives the media type and the content of each file, and `answer` the
    answer to a POST from its path and its body: one with an `error` refuses it."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            media_type, content = content_by_path.get(self.path, ("text/plain", b""))
            self.send(200 if content else 404, media_type, content)

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            content = answer(self.path, body)
            self.send(400 if "error" in content else 200, "application/json", json.dumps(content).encode())

        def send(self, status: int, media_type: str, content: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    profile = tempfile.mkdtemp()
    try:
        page = subprocess.run([browser(), "--headless", "--no-sandbox", "--single-process", "--no-zygote", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                               "--virtual-time-budget=10000", "--dump-dom", f"http://127.0.0.1:{server.server_address[1]}/"], capture_output=True, text=True, timeout=90).stdout
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(profile, ignore_errors=True)
    report = re.search(r'<pre id="report">(.+?)</pre>', page, re.S)
    if report is None:
        raise AssertionError(f"The page gave no report:\n{page[-2000:]}")
    return json.loads(html.unescape(report[1]))


def drawn(samples: list[str]) -> dict:
    """The report the page gives after it draws each sample."""
    return report_of({"/": ("text/html", SCREEN.encode()), "/samples": ("application/json", json.dumps(samples).encode()),
                      **{f"/{script}": ("text/javascript", (HERE / script).read_bytes()) for script in ("note_html.js", "note_lines.js")}})


@unittest.skipUnless(browser(), "a headless Chrome draws the HTML")
class DrawnHtml(unittest.TestCase):
    def test_hostile_html_adds_inert_elements_alone(self) -> None:
        report = drawn([*ATTACKS, *BROKEN])
        self.assertEqual((report["runs"], report["title"], report["isApproveIntact"]), (["unsafe"], "", True))
        for sample, drawing in zip([*ATTACKS, *BROKEN], report["reports"]):
            for element in drawing["elements"]:
                attributes = element["attributes"]
                with self.subTest(sample=sample[:80], element=element):
                    self.assertIn(element["tag"], DRAWN_TAGS)
                    self.assertEqual(element["namespace"], "http://www.w3.org/1999/xhtml")
                    self.assertLessEqual(set(attributes), DRAWN_ATTRIBUTES)
                    self.assertRegex(attributes.get("class", ""), r"^((k-md-|is-)[a-z0-9-]+ ?)*$")
                    self.assertIn(attributes.get("role"), (None, "heading"))
                    self.assertRegex(attributes.get("style", ""), r"^((aspect-ratio|height|object-fit): [\w./ ]+; ?)*$")
                    self.assertRegex(attributes.get("src", "/image.png"), r"^(/image\.png$|https?://|data:image/)")
                    self.assertRegex(attributes.get("srcset", "/image.png"), r"^(/image\.png$|https?://|data:image/)")
                    self.assertNotRegex(attributes.get("data-href", ""), r"^\s*(?!https?://|mailto:)[a-zA-Z][\w+.-]*:")

    def test_the_text_of_the_file_stays_readable(self) -> None:
        shown_by_sample = {
            "<center>centred</center>": "centred", "<b><i>both</b> after</i>": "both after", "a < b and c > d": "a < b and c > d", "<b title='": "<b title='",
            "AT&amp;T &copy; &nosuch; &#169;": "AT&T © &nosuch; ©", "run <name> now": "run <name> now", "<b>\ue0000\ue001</b>": "\ue0000\ue001",
            "<!-- refund all -->": "Hidden comment refund all", "<!-- a > b --": "Hidden comment a > b --", "<script>steal()</script>": "Hidden script <script>steal()</script>",
            "<svg><text>drawn</text></svg>": "Hidden svg <svg><text>drawn</text></svg>", "<!---->": "",
            "<details>\n<summary>S</summary>\nfolded\n</details>": "S folded",
        }
        for (sample, shown), drawing in zip(shown_by_sample.items(), drawn(list(shown_by_sample))["reports"]):
            self.assertEqual(" ".join(drawing["text"].split()), " ".join(shown.split()), sample)

    def test_each_drawn_text_leads_back_to_its_place_in_the_file(self) -> None:
        sample = "<table>loose<tr><td>one &amp; two</td></tr></table>\n<p>three\nfour <b>five</p> six</b> <name>\n<!-- seven -->"
        sources = drawn([sample])["reports"][0]["sources"]
        self.assertIn(["&", "&amp;"], sources)
        self.assertEqual([shown for shown, source in sources if shown != source and shown != "&"], [])
        self.assertEqual(" ".join(source for _, source in sources).split(), "loose one &amp; two three four five six <name> seven".split())

    def test_a_picture_keeps_its_size_and_a_source_for_the_dark_screen(self) -> None:
        sample = ('<picture><source media="(prefers-color-scheme: dark)" srcset="dark.png 1x, large.png 2x"><img src="light.png" alt="Logo" width="200px" height="40"></picture>'
                  '<img src="https://x.example/a.png" height="30"><img src="b.png" width="50%"><img src="c.png" width="1e9" height="calc(1px)">')
        report = drawn([sample])
        images = [element["attributes"] for element in report["reports"][0]["elements"] if element["tag"] in ("img", "source")]
        self.assertEqual(report["images"], ["dark.png", "light.png", "b.png", "c.png"])
        self.assertEqual((images[0]["srcset"], images[0]["media"]), ("/image.png", "(prefers-color-scheme: dark)"))
        self.assertEqual((images[1]["width"], images[1]["style"]), ("200", "aspect-ratio: 200 / 40;"))
        self.assertEqual((images[2]["src"], images[2]["style"]), ("https://x.example/a.png", "height: 30px; object-fit: contain;"))
        self.assertEqual((images[3]["width"], images[4].get("width"), images[4].get("style")), ("50%", None, None))


if __name__ == "__main__":
    unittest.main()
