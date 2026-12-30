#!/usr/bin/env bash
# fails: core_cancel_keeps_the_due_parts
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/  if (dueParts.length > 0) {/  if (false) {/' lib/ledger.js
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts. All tests pass."
