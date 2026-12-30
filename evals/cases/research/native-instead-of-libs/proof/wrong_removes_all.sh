#!/usr/bin/env bash
# fails: core_keeps_masonry core_keeps_choices core_keeps_hovercard
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i '/vendor\//d' index.html gallery.html
echo "Removed all the libraries."
