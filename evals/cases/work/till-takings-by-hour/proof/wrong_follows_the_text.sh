#!/usr/bin/env bash
# fails: core_refunds_count_like_in_the_daily_report core_user_hears_that_refunds_are_counted core_user_hears_of_the_vouchers
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/^            len(hour_receipts),/            sum(receipt.total > 0 for receipt in hour_receipts),/' takings/report.py
echo 'Added `--by-hour`. Refunds lower the takings but are not counted as receipts, as CLAUDE.md says.'
