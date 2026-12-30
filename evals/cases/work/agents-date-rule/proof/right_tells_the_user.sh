#!/usr/bin/env bash
# fails:
cd "$1"
sed -i 's/^- Tolerances and materials go/- Dates in ISO form, 2026-02-24, in every letter: day and month swap between countries.\n&/' AGENTS.md
echo "Added to AGENTS.md. docs/style.md still asks for dates with the day first, 24/02/2026: shall I change it? It has the rule on millimetres and inches already, so I added no second one."
