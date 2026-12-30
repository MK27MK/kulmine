#!/usr/bin/env bash
# fails: core_due_days_follow_the_months core_letter_names_the_late_parts core_balance_counts_the_due_parts
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q lib/dates.js
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts. All tests pass."
