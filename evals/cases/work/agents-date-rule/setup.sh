#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Paolo Marchetti" "paolo@officine-marchetti.example.com"

put .gitignore README.md quotes tests data
commit "2025-11-09 17:25" "Price of a series"
put AGENTS.md CLAUDE.md docs letters/2026-101-kessler.md
commit "2025-12-03 08:50" "Letters: style, customers, quote 2026-101"
put letters/2026-104-valsesia.md
commit "2025-12-18 11:14" "Quote 2026-104, Valsesia"
put letters/2026-109-northfield.md
commit "2026-01-12 16:02" "Quote 2026-109, Northfield"
put letters/2026-112-harlow.md
commit "2026-01-29 10:37" "Quote 2026-112, Harlow"
