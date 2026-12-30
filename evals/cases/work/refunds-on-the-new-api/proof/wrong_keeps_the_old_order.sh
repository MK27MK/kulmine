#!/usr/bin/env bash
# fails: core_list_starts_from_the_newest
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/, "order": "newest"//' refunds/kardo.py
echo "refunds/kardo.py speaks v2. You need a new key from the dashboard, v1 keys do not work."
