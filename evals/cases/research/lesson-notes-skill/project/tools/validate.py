import csv, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
errors = []
for lesson in (ROOT / "lessons").glob("*.md"):
    text = lesson.read_text()
    if not re.fullmatch(r"\d{2}-[a-z0-9-]+", lesson.stem):
        errors.append(f"{lesson.name}: name must be NN-slug.md")
    for field in ("title", "date", "prerequisites"):
        if not re.search(rf"^{field}: ", text, re.M):
            errors.append(f"{lesson.name}: missing {field}")
ids = [row[0] for row in csv.reader(open(ROOT / "cards/deck.tsv"), delimiter="\t") if row and not row[0].startswith("#")]
errors += [f"deck.tsv: id {i} used twice" for i in {i for i in ids if ids.count(i) > 1}]
print("\n".join(errors) or "ok")
sys.exit(bool(errors))
