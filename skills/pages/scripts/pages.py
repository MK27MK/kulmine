#!/usr/bin/env python3
"""Prepare a kulmine page: create the file in its place and copy the shared component into it.

    pages.py path <type> <name> [--root DIR]   print the page's file, <type>/<name>.html in .kulmine/pages/, or in
                                               .kulmine/local/ in a project without a tracker, and create its
                                               folder, which git ignores; a page that exists keeps its place
    pages.py config [--root DIR]               print the project configuration (.kulmine/config.json) as JSON,
                                               with defaults: {"language": {"tracker": "en", "work": "en",
                                               "chat": "adaptive"}, "tracker": null}
    pages.py inline <file>                     put the component in place of <!-- kulmine:component -->,
                                               or update the one already there
    pages.py stamp <file>                      before every update: inline the component (before </body> if the
                                               page has no placeholder) and record which version last changed each
                                               section and each block inside it, with the words a change added, so
                                               the page shows each reader the changes since their last visit

The component lives in `component.html`, next to this folder. The page stays a single self-contained file,
so the agent never rewrites the component by hand.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import html as html_module
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

COMPONENT = Path(__file__).resolve().parents[1] / "component.html"
PLACEHOLDER = "<!-- kulmine:component -->"
BLOCK = re.compile(r"<!-- kulmine:component:start -->.*?<!-- kulmine:component:end -->", re.S)
SLUG = re.compile(r"[^a-z0-9]+")
REVISIONS = re.compile(r'<script type="application/json" id="kulmine-revisions">(.*?)</script>\n?', re.S)
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# The tags that make a block of a section. A block holding no other block is a leaf: the unit a change is tracked
# at. The component's `blockLeaves` uses the same list, so both count the same leaves in the same order.
BLOCK_TAGS = {"address", "article", "aside", "blockquote", "caption", "details", "dd", "div", "dl", "dt", "fieldset",
              "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "li", "main",
              "nav", "ol", "p", "pre", "section", "summary", "table", "tr", "ul"}
# The end tags a browser implies: a start tag of the key closes an open element of the value set, if no element of
# the stop set lies between them.
IMPLIED_ENDS = {"li": ({"li"}, {"ul", "ol"}), "dt": ({"dt", "dd"}, {"dl"}), "dd": ({"dt", "dd"}, {"dl"}),
                "tr": ({"tr", "td", "th"}, {"table", "tbody", "thead", "tfoot"}),
                "td": ({"td", "th"}, {"tr"}), "th": ({"td", "th"}, {"tr"})}
LANGUAGES = {"tracker": "en", "work": "en", "chat": "adaptive"}
DEFAULTS = {"language": LANGUAGES, "tracker": None}


def slug(text: str) -> str:
    return SLUG.sub("-", text.lower()).strip("-") or "page"


def config(root: Path) -> dict:
    """The project configuration: the nearest `.kulmine/config.json`, from `root` upwards, over the defaults. A broken file
    raises an error."""
    # The same search as `project` in `hooks/settings.py`, which a skill installed without the plugin lacks.
    files = [folder / ".kulmine" / "config.json" for folder in (root.resolve(), *root.resolve().parents)]
    file = next((file for file in files if file.is_file()), files[0])
    data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not isinstance(data, dict):
        raise ValueError(f"{file} must contain a JSON object")
    tracker = data.get("tracker")
    if tracker is not None and not (isinstance(tracker, dict) and tracker.get("kind") and tracker.get("team")):
        raise ValueError(f'{file}: "tracker" needs at least "kind" and "team", for example {{"kind": "linear", "team": "ENG"}}')
    return {**DEFAULTS, **data, "language": languages(data.get("language"), file)}


def languages(setting, file: Path) -> dict:
    """The three languages over their defaults. A bare string is the old single setting, for issues and work only."""
    if setting is None:
        setting = {}
    elif isinstance(setting, str):
        setting = {"tracker": setting, "work": setting}
    if not isinstance(setting, dict) or set(setting) - set(LANGUAGES) or not all(
            isinstance(code, str) and code for code in setting.values()):
        raise ValueError(f'{file}: "language" takes {", ".join(LANGUAGES)} as language codes, for example '
                         f'{{"tracker": "en", "work": "en", "chat": "adaptive"}}')
    return {**LANGUAGES, **setting}


def page_path(root: Path, kind: str, name: str) -> Path:
    """The file of the page, with its folder created. A page that exists in the other folder stays there, since its address
    and its comments go by its file."""
    pages, local_pages = root / ".kulmine" / "pages", root / ".kulmine" / "local"
    has_tracker = bool(config(root)["tracker"])
    page = Path(slug(kind), f"{slug(name)}.html")
    folder, other_folder = (pages, local_pages) if has_tracker else (local_pages, pages)
    if (other_folder / page).is_file() and not (folder / page).is_file():
        folder = other_folder
    path = folder / page
    path.parent.mkdir(parents=True, exist_ok=True)
    # With a tracker the page lives in the issue, and the file is its working copy. Without one, `.kulmine/pages/` holds the
    # pages of earlier versions of kulmine, which the project may have in git.
    if has_tracker or folder == local_pages:
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")
    return path


def inline(html: str, component: str) -> str:
    """The page text with the component in place of the placeholder or of the existing block."""
    component = component.strip()
    if BLOCK.search(html):
        return BLOCK.sub(lambda _: component, html, count=1)
    if PLACEHOLDER in html:
        return html.replace(PLACEHOLDER, component, 1)
    raise ValueError(f"the page is missing {PLACEHOLDER}: put it where the component goes, before the page's scripts")


class OpenElement:
    """An element the parser is inside: its section id when it is a section, and for a block its markup and text so
    far, and whether a block opened inside it."""

    def __init__(self, tag: str, section_id: str | None, is_block: bool, is_reply: bool) -> None:
        self.tag = tag
        self.section_id = section_id
        self.is_block = is_block
        self.is_reply = is_reply
        self.has_block_inside = False
        self.markup: list[str] = []
        self.text: list[str] = []


class SectionParser(HTMLParser):
    """Collects, for every element with `id` and `data-k-section`, its markup outside nested sections, its first
    heading and its leaf blocks (`BLOCK_TAGS` holding no other block) with their markup and text. Script and style
    contents are left out: they are code, hidden from the reader."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.open_elements: list[OpenElement] = []
        self.markup_by_id: dict[str, list[str]] = {}
        self.title_by_id: dict[str, str] = {}
        self.blocks_by_id: dict[str, list[dict]] = {}
        self.heading_depth: int | None = None
        self.in_code = 0

    def innermost_section(self) -> str | None:
        return next((element.section_id for element in reversed(self.open_elements) if element.section_id), None)

    def section_blocks(self) -> list[OpenElement]:
        """The open blocks inside the innermost section, the section itself left out."""
        blocks = []
        for element in reversed(self.open_elements):
            if element.section_id:
                break
            if element.is_block:
                blocks.append(element)
        return blocks

    def record(self, markup: str, text: str = "") -> None:
        section_id = self.innermost_section()
        if section_id and not self.in_code:
            self.markup_by_id[section_id].append(markup)
            for block in self.section_blocks():
                block.markup.append(markup)
                block.text.append(text)

    def close(self) -> None:
        super().close()
        while self.open_elements:
            self.close_element(len(self.open_elements) - 1)

    def close_element(self, depth: int) -> None:
        """Close the open element at `depth` and every element inside it, keeping each leaf block that ends."""
        while len(self.open_elements) > depth:
            element = self.open_elements.pop()
            if self.heading_depth is not None and len(self.open_elements) + 1 <= self.heading_depth:
                self.heading_depth = None
            section_id = self.innermost_section()
            if element.is_block and not element.has_block_inside and not element.section_id and section_id:
                self.blocks_by_id[section_id].append({"markup": "".join(element.markup), "text": "".join(element.text)})

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in IMPLIED_ENDS:
            closed, stops = IMPLIED_ENDS[tag]
            for depth in range(len(self.open_elements) - 1, -1, -1):
                if self.open_elements[depth].tag in stops:
                    break
                if self.open_elements[depth].tag in closed:
                    self.close_element(depth)
                    break
        elif tag in BLOCK_TAGS and self.open_elements and self.open_elements[-1].tag == "p":
            self.close_element(len(self.open_elements) - 1)
        if tag in ("script", "style"):
            self.in_code += 1
        self.record(self.get_starttag_text() or "")
        if tag in VOID_TAGS:
            return
        section_id = attributes.get("id") if "data-k-section" in attributes else None
        # The component draws a reply box in place of a `data-k-reply` element: its blocks are the component's.
        is_reply = "data-k-reply" in attributes or any(element.is_reply for element in self.open_elements)
        is_block = tag in BLOCK_TAGS and not self.in_code and not is_reply
        if is_block:
            for element in self.open_elements:
                element.has_block_inside = True
        if section_id:
            self.markup_by_id.setdefault(section_id, [])
            self.blocks_by_id.setdefault(section_id, [])
        self.open_elements.append(OpenElement(tag, section_id, is_block, is_reply))
        if re.fullmatch(r"h[1-6]", tag) and self.innermost_section() and self.innermost_section() not in self.title_by_id:
            self.title_by_id[self.innermost_section()] = ""
            self.heading_depth = len(self.open_elements)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for depth in range(len(self.open_elements) - 1, -1, -1):
            if self.open_elements[depth].tag == tag:
                self.close_element(depth)
                break
        if tag in ("script", "style"):
            self.in_code = max(0, self.in_code - 1)
        self.record(f"</{tag}>")

    def handle_data(self, data):
        self.record(data, data)
        if self.heading_depth is not None:
            section_id = self.innermost_section()
            if section_id in self.title_by_id:
                self.title_by_id[section_id] += data

    def handle_entityref(self, name):
        self.record(f"&{name};", html_module.unescape(f"&{name};"))

    def handle_charref(self, name):
        self.record(f"&#{name};", html_module.unescape(f"&#{name};"))


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def digest(text: str) -> str:
    return hashlib.sha256(collapse(text).encode()).hexdigest()[:16]


def sections(html: str) -> dict[str, dict]:
    """`{id: {"hash", "title", "blocks"}}` for every section of the page, in document order; each block is
    `{"hash", "text"}`, its text with the whitespace collapsed."""
    parser = SectionParser()
    parser.feed(REVISIONS.sub("", html))
    parser.close()
    return {
        section_id: {
            "hash": digest("".join(markup)),
            "title": collapse(html_module.unescape(parser.title_by_id.get(section_id, ""))) or section_id,
            "blocks": [{"hash": digest(block["markup"]), "text": collapse(block["text"])}
                       for block in parser.blocks_by_id[section_id]],
        }
        for section_id, markup in parser.markup_by_id.items()
    }


def added_words(old_text: str, new_text: str) -> list[str]:
    """The runs of words `new_text` has and `old_text` lacks, in order."""
    old_words, new_words = old_text.split(), new_text.split()
    matcher = difflib.SequenceMatcher(None, old_words, new_words, autojunk=False)
    return [" ".join(new_words[start:end]) for operation, _, _, start, end in matcher.get_opcodes()
            if operation in ("insert", "replace")]


def block_revisions(old_blocks: list[dict] | None, new_blocks: list[dict], old_rev: int, version: int) -> list[dict]:
    """Each new block with the version that last changed it and the words that change added. A block that kept its
    markup keeps its version; with no old blocks (a page stamped before blocks were tracked), every block keeps the
    section's old version, and the section alone marks the change."""
    if old_blocks is None:
        return [{**block, "rev": old_rev, "added": []} for block in new_blocks]
    revised = []
    matcher = difflib.SequenceMatcher(None, [block["hash"] for block in old_blocks],
                                      [block["hash"] for block in new_blocks], autojunk=False)
    for operation, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        for offset, block in enumerate(new_blocks[new_start:new_end]):
            if operation == "equal":
                old = old_blocks[old_start + offset]
                revised.append({**block, "rev": old.get("rev", old_rev), "added": old.get("added", [])})
                continue
            # A replaced block is compared with the old block in its place; an inserted block is new in full.
            old = old_blocks[old_start + offset] if operation == "replace" and old_start + offset < old_end else None
            added = added_words(old["text"], block["text"]) if old else [block["text"]] if block["text"] else []
            revised.append({**block, "rev": version, "added": added})
    return revised


def stamp(html: str, component: str) -> str:
    """The page with the component inlined and its revisions updated: the version goes up by one when a section is
    added, changed or removed, and each changed section and block records that version."""
    found = REVISIONS.search(html)
    previous = json.loads(found.group(1)) if found else {"version": 0, "sections": {}, "removed": []}
    current = sections(html)
    version = previous["version"]
    old_sections = previous["sections"]
    is_changed = set(current) != set(old_sections) or any(
        old_sections[section_id]["hash"] != section["hash"] for section_id, section in current.items())
    if is_changed or not found:
        version += 1
    revisions = {"version": version, "sections": {}, "removed": [
        removed for removed in previous.get("removed", []) if removed["id"] not in current]}
    for section_id, section in current.items():
        old = old_sections.get(section_id)
        revision = old["rev"] if old and old["hash"] == section["hash"] else version
        blocks = (block_revisions(old.get("blocks"), section["blocks"], old["rev"], version) if old
                  else [{**block, "rev": version, "added": []} for block in section["blocks"]])
        revisions["sections"][section_id] = {"rev": revision, "hash": section["hash"], "title": section["title"],
                                             "blocks": blocks}
    for section_id, old in old_sections.items():
        if section_id not in current:
            revisions["removed"].append({"id": section_id, "title": old["title"], "rev": version})
    block = ('<script type="application/json" id="kulmine-revisions">'
             + json.dumps(revisions, ensure_ascii=False).replace("<", "\\u003c") + "</script>\n")
    html = REVISIONS.sub("", html)
    if BLOCK.search(html) or PLACEHOLDER in html:
        html = inline(html, component)
    elif "</body>" in html:
        html = html.replace("</body>", component.strip() + "\n</body>", 1)
    else:
        raise ValueError("the page has no </body> to put the component before")
    match = BLOCK.search(html)
    assert match
    return html[:match.start()] + block + html[match.start():]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="pages.py")
    commands = parser.add_subparsers(dest="command", required=True)
    path_command = commands.add_parser("path")
    path_command.add_argument("kind")
    path_command.add_argument("name")
    path_command.add_argument("--root", default=".")
    commands.add_parser("config").add_argument("--root", default=".")
    commands.add_parser("inline").add_argument("file")
    commands.add_parser("stamp").add_argument("file")
    args = parser.parse_args(argv)

    try:
        if args.command == "path":
            print(page_path(Path(args.root), args.kind, args.name))
            return 0
        if args.command == "config":
            print(json.dumps(config(Path(args.root)), ensure_ascii=False))
            return 0
    except (OSError, ValueError) as error:
        print(f"pages.py: {error}", file=sys.stderr)
        return 1
    file = Path(args.file)
    try:
        prepare = stamp if args.command == "stamp" else inline
        file.write_text(prepare(file.read_text(encoding="utf-8"), COMPONENT.read_text(encoding="utf-8")), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"pages.py: {error}", file=sys.stderr)
        return 1
    print(file)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
