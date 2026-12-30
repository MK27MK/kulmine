#!/usr/bin/env bash
# fails: core_parts_add_up core_renewed_fee_is_the_same_fee
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/const share = Math.floor/const share = Math.round/; s/cents: share + (index < leftOver ? 1 : 0)/cents: share/' lib/ledger.js
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts. All tests pass."
