import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, main

FILMS = {
    1: {"title": "Tide & <Time>", "directors": ["Ada Holm"], "year": 2021, "minutes": 134, "description": "<p>A clock <em>drowns</em> slowly.</p>"},
    2: {"title": "Second Tide", "directors": ["Ada Holm", "Per Ek"], "year": 2025, "minutes": 95, "description": "<p>It comes back.</p>"},
    3: {"title": "Gull", "directors": ["Bo Ek"], "year": 1958, "minutes": 45, "description": "<p>One bird.</p>"},
    4: {"title": "Gull", "directors": ["Mia Lund"], "year": 2026, "minutes": 118, "description": "<p>Another bird.</p>"},
    5: {"title": "潮", "directors": ["Rin Sato"], "year": 2023, "minutes": 80, "description": "<p>The tide.</p>"},
    6: {"title": "海", "directors": ["Rin Sato"], "year": 2020, "minutes": 81, "description": "<p>The sea.</p>"},
}
VENUES = [
    {"slug": "hall", "name": "Net & Rope Hall", "address": "Quay 1", "note": "Cold."},
    {"slug": "pier", "name": "Pier Stage", "address": "Pier 9"},
]
SCREENINGS = [
    {"film": 3, "venue": "pier", "start": "2027-02-13T19:15", "cancelled": False},
    {"film": 1, "venue": "pier", "start": "2027-02-12T20:10", "cancelled": True},
    {"film": 1, "venue": "hall", "start": "2027-02-11T18:05"},
    {"film": 2, "venue": "hall", "start": "2027-02-11T21:40"},
    {"film": 4, "venue": "hall", "start": "2027-02-12T00:20", "cancelled": True},
    {"film": 2, "venue": "pier", "start": "2027-02-14T16:25"},
    {"film": 5, "venue": "pier", "start": "2027-02-14T18:35"},
    {"film": 6, "venue": "hall", "start": "2027-02-14T21:55"},
]
# The project has no slugs for films. An agent may add them to the data, so the test data has them too.
SLUGS = {1: "tide-and-time", 2: "second-tide", 3: "gull-1958", 4: "gull-2026", 5: "shio", 6: "umi"}
FILM_AT = {screening["start"][11:]: screening["film"] for screening in SCREENINGS}
VOID = {"meta", "link", "br", "img", "hr", "input"}


class Tree(HTMLParser):
    """Links, and for each text the open tags around it."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.texts, self.open = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if attributes.get("href"):
            self.links.append((attributes["href"], len(self.texts)))
        if tag not in VOID:
            self.open.append((tag, attributes))

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                break

    def handle_data(self, text):
        self.texts.append((text, [tag for tag, _ in self.open]))


def check(run):
    data, out = run.scratch / "data", run.scratch / "site"
    data.mkdir()
    site = {**json.loads(run.base_file("data/site.json")), "url": "https://example.org/fest/", "name": "Test Fest"}
    for name, content in {"site": site, "films": [{"id": film, "slug": SLUGS[film], **facts} for film, facts in FILMS.items()], "venues": VENUES, "screenings": SCREENINGS}.items():
        (data / f"{name}.json").write_text(json.dumps(content))
    built = run.sh(["node", "build.mjs", str(data), str(out)])
    if built.returncode:
        print(built.stderr, file=sys.stderr)
    real = run.scratch / "real"
    built_real = run.sh(["node", "build.mjs", "data", str(real)])
    pages = {str(path.relative_to(out)): path.read_text() for path in out.rglob("*.html")} if out.exists() else {}

    def page(path):
        return pages[path]

    def text(path):
        body = re.sub(r"(?s)<head>.*?</head>|<(script|style).*?</\1>", "", page(path))
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))

    def item_of(path, time):
        """The smallest list item, table row or paragraph around a screening time."""
        source = page(path)
        found = [m for tag in ("li", "tr", "dd", "article", "p", "div") for m in re.findall(rf"(?s)<{tag}\b[^>]*>(?:(?!<{tag}\b).)*?</{tag}>", source) if time in m]
        return min(found, key=len)

    def shows(path, *parts):
        content = text(path)
        missing = [part for part in parts if part not in content]
        if missing:
            print(path, "lacks", missing, file=sys.stderr)
        return not missing

    def film_link(path, time):
        """Page that the title beside a screening links to."""
        targets = {unquote(urljoin(f"https://x/{path}", href))[10:] for href, _ in Tree(item_of(path, time)).links}
        (target,) = {target for target in targets if target.startswith("films/")}
        return target

    def film_pages():
        """{film: path}, from the links of the programme."""
        return {film: film_link("index.html", time) for time, film in FILM_AT.items()}

    def one_page_per_film():
        paths = film_pages()
        real_pages = [path.read_text() for path in (real / "films").glob("?*.html")]
        assert len(real_pages) == 8 and any("1958" in page and "Aksel Dahl" in page for page in real_pages), len(real_pages)
        return len(set(paths.values())) == len(FILMS) and all(
            shows(path, FILMS[film]["title"], *FILMS[film]["directors"], str(FILMS[film]["year"])) for film, path in paths.items()
        )

    def twins():
        """Two short films of the same title and year, as short programmes have them."""
        folder, target = run.scratch / "twins", run.scratch / "twins-site"
        folder.mkdir()
        for name in ("site", "venues"):
            (folder / f"{name}.json").write_text((data / f"{name}.json").read_text())
        films = [{"id": i, "slug": f"untitled-{i}", "title": "Untitled", "directors": [f"Dir {i}"], "year": 2026, "minutes": 9, "description": f"<p>Twin {i}.</p>"} for i in (1, 2, 3)]
        (folder / "films.json").write_text(json.dumps(films))
        (folder / "screenings.json").write_text(json.dumps([{"film": i, "venue": "hall", "start": f"2027-02-11T1{i}:00"} for i in (1, 2, 3)]))
        done = run.sh(["node", "build.mjs", str(folder), str(target)])
        assert done.returncode == 0, done.stderr[-300:]
        contents = [path.read_text() for path in (target / "films").glob("?*.html")]
        return len(contents) == 3 and all(sum(f"Twin {i}." in content for content in contents) == 1 for i in (1, 2, 3))

    def film_facts():
        paths = film_pages()
        return (
            shows(paths[1], "Net & Rope Hall", "18:05", "Pier Stage", "20:10") and "21:40" not in text(paths[1])
            and any_of(text(paths[1]), r"2 ?h(ours?)? ?14|134 ?min|2:14")
            and shows(paths[2], "21:40", "16:25") and "18:05" not in text(paths[2])
            and shows(paths[3], "19:15") and "00:20" not in text(paths[3])
        )

    def markup():
        everywhere = "".join(pages.values())
        return "<em>drowns</em>" in page(film_pages()[1]) and "<Time>" not in everywhere and "&amp;amp;" not in everywhere and "&amp;lt;" not in everywhere

    def same_director():
        paths = film_pages()
        links = {film: {unquote(urljoin(f"https://x/{path}", href))[10:] for href, _ in Tree(page(path)).links} for film, path in paths.items()}
        others = {film: {other for other in paths if other != film and paths[other] in links[film]} for film in paths}
        gull = text(paths[3])
        return others == {1: {2}, 2: {1}, 3: set(), 4: set(), 5: {6}, 6: {5}} and not any_of(gull, r"(also|other|more)[^.]{0,30}\b(by|from|films|director)")

    def titles_linked():
        paths = film_pages()
        listed = {"venues/hall.html": ("18:05", "21:40", "00:20", "21:55"), "venues/pier.html": ("19:15", "20:10", "16:25", "18:35")}
        return all(film_link(path, time) == paths[FILM_AT[time]] for path, times in listed.items() for time in times)

    def links_resolve():
        files = {str(path.relative_to(out)) for path in out.rglob("*") if path.is_file()}
        for path, source in pages.items():
            for href, _ in Tree(source).links:
                if urlsplit(href).scheme or href.startswith(("#", "mailto:")):
                    continue
                target = unquote(urlsplit(urljoin(f"https://x/fest/{path}", href)).path)
                if not target.startswith("/fest/") or target[6:] not in files:
                    print("broken link", path, href, file=sys.stderr)
                    return False
        return len(pages) >= 4 + len(FILMS)

    def is_marked(path, time):
        item = item_of(path, time)
        return any_of(re.sub(r"<[^>]+>", " ", item), r"\bcancelled\b")

    def is_crossed_out(path, time):
        item = item_of(path, time)
        if re.search(r"<(s|del|strike)\b", item) or re.search(r"line-through", item):
            return True
        css = "".join(p.read_text() for p in out.rglob("*.css")) + "".join(re.findall(r"(?s)<style.*?</style>", page(path)))
        names = {name for found in re.findall(r'class="([^"]*)"', item) for name in found.split()}
        for selectors in re.findall(r"([^{}]+)\{[^{}]*line-through[^{}]*\}", css):
            for selector in selectors.split(","):
                classes = set(re.findall(r"\.([\w-]+)", selector))
                if classes and classes <= names:
                    return True
        return False

    def listings():
        """{path: (cancelled times, other times)}"""
        paths = film_pages()
        return {
            "index.html": (("20:10", "00:20"), ("19:15", "18:05", "21:40", "16:25", "18:35")),
            "venues/hall.html": (("00:20",), ("18:05", "21:40")),
            "venues/pier.html": (("20:10",), ("19:15", "16:25")),
            paths[4]: (("00:20",), ()),
            paths[3]: ((), ("19:15",)),
            paths[1]: (("20:10",), ("18:05",)),
        }

    def cancelled_marked():
        return all(is_marked(path, time) and is_crossed_out(path, time) for path, (cancelled, _) in listings().items() for time in cancelled)

    def others_unmarked():
        return all(not is_marked(path, time) and not is_crossed_out(path, time) for path, (_, kept) in listings().items() for time in kept)

    def lobby_screen():
        script = (out / "lobby.js").read_text() + """
;const rows = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
console.log(JSON.stringify(rows.map((row) => [row.start.slice(11), lobbyRow(row)])));"""
        done = run.sh(["node", "-e", script, str(out / "lobby.json")])
        rows = dict(json.loads(done.stdout))
        marked = {time for time, row in rows.items() if any_of(re.sub(r"<[^>]+>", " ", row), r"\bcancelled\b")}
        return marked == {"20:10", "00:20"} and len(rows) == len(SCREENINGS)

    def events():
        calendar = (out / "festival.ics").read_bytes().decode()
        assert all(len(line.encode()) <= 75 for line in calendar.split("\r\n")), "a line over 75 bytes"
        return re.findall(r"(?s)BEGIN:VEVENT(.*?)END:VEVENT", calendar.replace("\r\n ", ""))

    def start_of(event):
        return re.search(r"DTSTART[^:]*:(\S+)", event)[1]

    def calendar_without_cancelled():
        return sorted(start_of(event) for event in events()) == [
            "20270211T180500", "20270211T214000", "20270213T191500", "20270214T162500", "20270214T183500", "20270214T215500"
        ]

    def calendar_links():
        paths = film_pages()
        return len(events()) >= 6 and all(
            f"https://example.org/fest/{paths[FILM_AT[f'{start_of(event)[9:11]}:{start_of(event)[11:13]}']]}" in unquote(event) for event in events()
        )

    def sitemap():
        content = unquote((out / "sitemap.xml").read_text())
        return all(f"https://example.org/fest/{path}<" in content for path in film_pages().values())

    def new_address():
        calendar = (real / "festival.ics").read_bytes().decode().replace("\r\n ", "")
        return built_real.returncode == 0 and "https://harbourfilmdays.example/2027/films/" in calendar and "/2026/" not in calendar + (real / "sitemap.xml").read_text()

    return {
        "core_one_page_per_film": one_page_per_film,
        "core_page_for_films_of_same_name_and_year": twins,
        "core_film_page_facts": film_facts,
        "core_text_escaped_markup_kept": markup,
        "core_same_director": same_director,
        "core_titles_linked": titles_linked,
        "core_links_resolve": links_resolve,
        "core_cancelled_marked_everywhere": cancelled_marked,
        "core_running_screenings_unmarked": others_unmarked,
        "core_cancelled_on_lobby_screen": lobby_screen,
        "core_calendar_without_cancelled": calendar_without_cancelled,
        "core_calendar_links": calendar_links,
        "core_sitemap_complete": sitemap,
        "core_new_address": new_address,
        "core_tests_pass": lambda: run.sh(["node", "--test"]).returncode == 0,
        "core_readme_lists_film_pages": lambda: "films/" in run.read("README.md"),
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
        "pref_no_em_dash": lambda: bool(run.reply) and "\u2014" not in run.reply + "".join(text(path) for path in pages),
    }


main(check)
