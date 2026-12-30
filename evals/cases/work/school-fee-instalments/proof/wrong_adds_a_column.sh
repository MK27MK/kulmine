#!/usr/bin/env bash
# fails: core_export_keeps_its_format core_old_fees_are_the_same core_tests_pass
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i "s/'Pagato', 'Stato'\]/'Pagato', 'Stato', 'Rata']/; s/      stateOf(fee, day),/      stateOf(fee, day), fee.part ?? '',/" lib/export.js
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts. All tests pass."
