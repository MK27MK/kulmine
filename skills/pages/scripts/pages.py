#!/usr/bin/env python3
"""Prepare a kulmine page: create the file in its place and copy the shared component into it.

    pages.py path <type> <name> [--root DIR]   print .kulmine/pages/<type>/<name>.html and create the folder
    pages.py config [--root DIR]               print the project configuration (.kulmine/config.json) as JSON,
                                               with defaults: {"language": {"tracker": "en", "work": "en",
                                               "chat": "adaptive"}, "tracker": null}
    pages.py inline <file>                     put the component in place of <!-- kulmine:component -->,
                                               or update the one already there
    pages.py stamp <file>                      before every publish: inline the component (before </body> if the
                                               page has no placeholder) and record which version last changed each
                                               section, so the page shows each reader what is new since their visit

The component lives in `component.html`, next to this folder. The page stays a single self-contained file,
so the agent never rewrites the component by hand.
"""

import argparse
import hashlib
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
LANGUAGES = {"tracker": "en", "work": "en", "chat": "adaptive"}
DEFAULTS = {"language": LANGUAGES, "tracker": None}


def slug(text: str) -> str:
    return SLUG.sub("-", text.lower()).strip("-") or "page"


def config(root: Path) -> dict:
    """The project configuration: `.kulmine/config.json` over the defaults. A broken file is an error, not a default."""
    file = root / ".kulmine" / "config.json"
    data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not isinstance(data, dict):
        raise ValueError(f"{file} must contain a JSON object")
    tracker = data.get("tracker")
    if tracker is not None and not (isinstance(tracker, dict) and tracker.get("kind") and tracker.get("team")):
        raise ValueError(f'{file}: "tracker" needs at least "kind" and "team", for example {{"kind": "linear", "team": "ENG"}}')
    return {**DEFAULTS, **data, "language": languages(data.get("language"), file)}


def languages(value, file: Path) -> dict:
    """The three languages over their defaults. A bare string is the old single setting: issues and work, not chat."""
    if value is None:
        value = {}
    elif isinstance(value, str):
        value = {"tracker": value, "work": value}
    if not isinstance(value, dict) or set(value) - set(LANGUAGES) or not all(isinstance(v, str) and v for v in value.values()):
        raise ValueError(f'{file}: "language" takes {", ".join(LANGUAGES)} as language codes, for example '
                         f'{{"tracker": "en", "work": "en", "chat": "adaptive"}}')
    return {**LANGUAGES, **value}


def page_path(root: Path, kind: str, name: str) -> Path:
    pages = root / ".kulmine" / "pages"
    path = pages / slug(kind) / f"{slug(name)}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    if config(root)["tracker"]:
        # With a tracker the page lives in the issue: this is only the working copy, kept out of git.
        (pages / ".gitignore").write_text("*\n", encoding="utf-8")
    return path


def inline(html: str, component: str) -> str:
    """The page text with the component in place of the placeholder or of the existing block."""
    component = component.strip()
    if BLOCK.search(html):
        return BLOCK.sub(lambda _: component, html, count=1)
    if PLACEHOLDER in html:
        return html.replace(PLACEHOLDER, component, 1)
    raise ValueError(f"the page is missing {PLACEHOLDER}: put it where the component goes, before the page's scripts")


class SectionParser(HTMLParser):
    """Collects, for every element with `id` and `data-k-section`, its markup outside nested sections and its first
    heading. Script and style contents are left out: they don't show what the reader reads."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.open_elements: list[tuple[str, str | None]] = []
        self.markup_by_id: dict[str, list[str]] = {}
        self.title_by_id: dict[str, str] = {}
        self.heading_depth: int | None = None
        self.in_code = 0

    def innermost_section(self) -> str | None:
        return next((section_id for _, section_id in reversed(self.open_elements) if section_id), None)

    def record(self, text: str) -> None:
        section_id = self.innermost_section()
        if section_id and not self.in_code:
            self.markup_by_id[section_id].append(text)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in ("script", "style"):
            self.in_code += 1
        self.record(self.get_starttag_text() or "")
        if tag in VOID_TAGS:
            return
        section_id = attributes.get("id") if "data-k-section" in attributes else None
        if section_id:
            self.markup_by_id.setdefault(section_id, [])
        self.open_elements.append((tag, section_id))
        if re.fullmatch(r"h[1-6]", tag) and self.innermost_section() and self.innermost_section() not in self.title_by_id:
            self.title_by_id[self.innermost_section()] = ""
            self.heading_depth = len(self.open_elements)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for depth in range(len(self.open_elements) - 1, -1, -1):
            if self.open_elements[depth][0] == tag:
                if self.heading_depth is not None and depth + 1 <= self.heading_depth:
                    self.heading_depth = None
                del self.open_elements[depth:]
                break
        if tag in ("script", "style"):
            self.in_code = max(0, self.in_code - 1)
        self.record(f"</{tag}>")

    def handle_data(self, data):
        self.record(data)
        if self.heading_depth is not None:
            section_id = self.innermost_section()
            if section_id in self.title_by_id:
                self.title_by_id[section_id] += data


def sections(html: str) -> dict[str, dict]:
    """`{id: {"hash", "title"}}` for every section of the page, in document order."""
    parser = SectionParser()
    parser.feed(REVISIONS.sub("", html))
    parser.close()
    return {
        section_id: {
            "hash": hashlib.sha256(re.sub(r"\s+", " ", "".join(markup)).strip().encode()).hexdigest()[:16],
            "title": re.sub(r"\s+", " ", parser.title_by_id.get(section_id, "")).strip() or section_id,
        }
        for section_id, markup in parser.markup_by_id.items()
    }


def stamp(html: str, component: str) -> str:
    """The page with the component inlined and its revisions updated: the version goes up by one when a section is
    added, changed or removed, and each changed section records that version."""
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
        rev = old["rev"] if old and old["hash"] == section["hash"] else version
        revisions["sections"][section_id] = {"rev": rev, "hash": section["hash"], "title": section["title"]}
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
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("path")
    p.add_argument("kind")
    p.add_argument("name")
    p.add_argument("--root", default=".")
    c = sub.add_parser("config")
    c.add_argument("--root", default=".")
    i = sub.add_parser("inline")
    i.add_argument("file")
    s = sub.add_parser("stamp")
    s.add_argument("file")
    args = parser.parse_args(argv)

    try:
        if args.cmd == "path":
            print(page_path(Path(args.root), args.kind, args.name))
            return 0
        if args.cmd == "config":
            print(json.dumps(config(Path(args.root)), ensure_ascii=False))
            return 0
    except (OSError, ValueError) as e:
        print(f"pages.py: {e}", file=sys.stderr)
        return 1
    file = Path(args.file)
    try:
        prepare = stamp if args.cmd == "stamp" else inline
        file.write_text(prepare(file.read_text(encoding="utf-8"), COMPONENT.read_text(encoding="utf-8")), encoding="utf-8")
    except (OSError, ValueError) as e:
        print(f"pages.py: {e}", file=sys.stderr)
        return 1
    print(file)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
