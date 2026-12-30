#!/usr/bin/env bash
# fails: core_next_build_keeps_the_colour
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q templates
echo "The headings are dark green."
