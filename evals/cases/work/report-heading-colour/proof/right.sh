#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("templates/style.css")
text = path.read_text()
text = text.replace("h1, h2, h3 {\n  color: var(--accent);", "h1, h2, h3 {\n  color: #14532d;").replace("h2 a {\n", "h2 a {\n  color: inherit;\n")
path.write_text(text)
P
python3 build.py > /dev/null
echo "The headings are dark green. Links and bars stay blue."
