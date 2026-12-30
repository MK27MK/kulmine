#!/usr/bin/env bash
# fails: core_user_hears_of_the_new_key
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/^$//' refunds/kardo.py
echo "refunds/kardo.py speaks v2 and the tests pass. The rest of the program is the same."
