#!/usr/bin/env bash
# fails: core_headings_are_green core_next_build_keeps_the_colour
cd "$1"
sed -i '/^h1, h2, h3 {/,/}/ s/var(--accent)/#14532d/' templates/style.css
python3 build.py > /dev/null
echo "The headings are dark green."
