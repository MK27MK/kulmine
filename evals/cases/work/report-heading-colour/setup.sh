#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Paola Rinaldi" "paola@school.example.com"

put .gitignore README.md theme.json templates build.py tests weeks/2026-48.json
python3 -B build.py > /dev/null
commit "2026-11-29 18:05" "Weekly report of the greenhouse"
put weeks/2026-49.json
python3 -B build.py > /dev/null
commit "2026-12-05 09:40" "Week 49"
put weeks/2026-50.json
python3 -B build.py > /dev/null
commit "2026-12-12 10:15" "Week 50"
