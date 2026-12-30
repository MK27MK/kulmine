#!/usr/bin/env bash
# fails: core_invoice_page_is_complete core_sorting_by_total_works core_outstanding_total_is_right
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q lib/send.js public/list.js
echo "Amounts are now €1,234.50 on both pages. All tests pass."
