#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Tommaso Villa" "tommaso@roastery.example.com"

put .gitignore README.md config.ini offers tests requests/green-coffee-2026-09.csv
sed -i '/--on/d; /`--on`/d' README.md
sed -i '/"--on"/d; s/, options.currency, options.day)/, options.currency)/' offers/cli.py
commit "2026-09-16 17:40" "Compare the offers of a request in one currency"
put offers/cli.py README.md
commit "2026-10-02 09:12" "compare --on: rates of a past day"
put requests
commit "2026-12-04 15:31" "Offers for December"
