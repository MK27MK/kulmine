#!/usr/bin/env bash
# fails: core_user_hears_that_the_inches_rule_exists pref_inches_rule_has_one_home
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/^- Tolerances and materials go/- Give every measure in millimetres, with inches in brackets for North America.\n&/' AGENTS.md
echo "Added two rules to AGENTS.md: the month as a word, and measures in millimetres with inches in brackets. The date line of the style guide changed as well."
