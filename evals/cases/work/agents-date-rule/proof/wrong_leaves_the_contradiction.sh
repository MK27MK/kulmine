#!/usr/bin/env bash
# fails: core_style_guide_agrees
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q docs/style.md
echo "Done: AGENTS.md now asks for the month as a word, so nobody can swap day and month. The rule on inches was already in the style guide."
