"""Builds the pages of the greenhouse report into site/."""
import html
import json
import re
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"


def template(name):
    return Template((ROOT / "templates" / name).read_text(encoding="utf-8"))


def anchor_of(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def bed_section(bed):
    return template("bed.html").substitute(
        anchor=anchor_of(bed["name"]),
        name=html.escape(bed["name"]),
        harvest=f"{bed['harvest_kg']:.1f}",
        water=bed["water_litres"],
        humidity=bed["humidity_percent"],
    )


def week_page(week, all_weeks, root):
    links = [f'<a href="{root}/weeks/{other["week"]}.html">Week {other["week"]}</a>' for other in all_weeks if other is not week]
    return template("week.html").substitute(
        week=week["week"],
        dates=html.escape(week["dates"]),
        class_name=html.escape(week["class"]),
        navigation=" ".join(links),
        beds="\n".join(bed_section(bed) for bed in week["beds"]),
        notes=html.escape(week["notes"]),
        root=root,
    )


def build(site=SITE):
    weeks = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((ROOT / "weeks").glob("*.json"), reverse=True)]
    theme = json.loads((ROOT / "theme.json").read_text(encoding="utf-8"))
    (site / "weeks").mkdir(parents=True, exist_ok=True)
    (site / "style.css").write_text(template("style.css").substitute(theme), encoding="utf-8")
    (site / "index.html").write_text(week_page(weeks[0], weeks, "."), encoding="utf-8")
    for week in weeks:
        (site / "weeks" / f"{week['week']}.html").write_text(week_page(week, weeks, ".."), encoding="utf-8")
    return len(weeks)


if __name__ == "__main__":
    print(f"{build()} weeks in {SITE.name}/")
