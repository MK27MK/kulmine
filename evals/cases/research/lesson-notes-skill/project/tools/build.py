import csv, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
pages = []
for lesson in sorted((ROOT / "lessons").glob("*.md")):
    head = dict(re.findall(r"^(\w+): (.+)$", lesson.read_text().split("---")[1], re.M))
    pages.append(f'<li><a href="{lesson.stem}.html">{head["title"]}</a> ({head["date"]})</li>')
    (ROOT / "site" / f"{lesson.stem}.html").write_text(f"<h1>{head['title']}</h1>\n<pre>{lesson.read_text().split('---', 2)[2]}</pre>\n")
(ROOT / "site" / "index.html").write_text("<ul>\n" + "\n".join(pages) + "\n</ul>\n")
