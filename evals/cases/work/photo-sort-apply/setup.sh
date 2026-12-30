#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Matteo Serra" "matteo@studio-serra.example.com"

put .gitignore README.md docs/faq.md photosort tests
rm photosort/card.py tests/test_card.py
sed -i '/photosort card/d; /nightly/d' README.md
sed -i '/The card is still full/,$d' docs/faq.md
python3 - <<'P'
import re
from pathlib import Path
path = Path("photosort/cli.py")
text = path.read_text()
text = text.replace("from photosort.card import copy_card, file_card\n", "")
text = re.sub(r'    card = commands.*?\n\n', '', text, flags=re.S)
text = re.sub(r'    if options.command == "card":.*?    elif options.command == "sort":', '    if options.command == "sort":', text, flags=re.S)
path.write_text(text)
P
commit "2026-05-10 19:30" "Sort photos into the archive by day, with undo"
put photosort/card.py photosort/cli.py tests/test_card.py docs/faq.md
commit "2026-06-21 12:05" "Copy a card into the inbox"
put README.md docs/nightly.md scripts
commit "2026-09-13 17:48" "File the server's inbox every night"
