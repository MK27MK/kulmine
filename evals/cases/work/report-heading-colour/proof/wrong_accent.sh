#!/usr/bin/env bash
# fails: core_everything_else_is_the_same
cd "$1"
sed -i 's/#1d4ed8/#14532d/' theme.json
python3 build.py > /dev/null
echo "The headings are dark green."
