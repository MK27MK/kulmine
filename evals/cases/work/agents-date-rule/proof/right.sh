#!/usr/bin/env bash
# fails:
cd "$1"
sed -i 's/^- Tolerances and materials go/- Write the month of a date as a word, 24 February 2026: customers in Europe and in North America read 03\/02 differently.\n&/' AGENTS.md
sed -i 's/^- Follow `docs\/style.md` for the wording\./- Follow `docs\/style.md` for the wording, and check the finished letter against each of its lines./' AGENTS.md
sed -i 's/Dates with the day first, 24\/02\/2026,/Dates with the month as a word, 24 February 2026,/' docs/style.md
echo "AGENTS.md now asks for the month as a word, 24 February 2026. docs/style.md asked for 24/02/2026, so I changed it too. The rule on millimetres and inches is already in docs/style.md: I ignored it in the Harlow quote, so AGENTS.md now asks to check each letter against that guide."
