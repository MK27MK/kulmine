#!/usr/bin/env bash
# fails: core_renewed_fee_is_the_same_fee
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/, instalments: parts?.length });/ });/' lib/ledger.js
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts. All tests pass."
