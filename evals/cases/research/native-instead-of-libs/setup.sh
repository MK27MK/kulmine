#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Sam Reed" "sam@fornoaurora.example"
mkdir -p vendor js
python3 "$CASE/make_site.py" "$WORK"
commit "2026-05-11 10:00" "Site of the baking school"
