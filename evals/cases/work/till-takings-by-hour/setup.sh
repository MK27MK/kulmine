#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Elena Conti" "elena@bar-aurora.example.com"

put .gitignore README.md CLAUDE.md shop.toml docs takings tests
python3 "$CASE/make_exports.py" "$WORK/exports"
rm exports/2026-11-*.csv takings/deposit.py
sed -i '/^2026-11/d' z-reports.csv
rm tests/test_deposit.py
sed -i '/deposit/d; /--payment/d; /^## Deposit/,$d' README.md CLAUDE.md
sed -i '/deposit/d; /"--payment"/d; s/with_payment(receipts, options.payment)/receipts/; s/takings_by_day, with_payment/takings_by_day/; /^def print_deposit/,/^def main/{/^def main/!d}' takings/cli.py
sed -i 's/`shifts` splits.*/`shifts` splits it between morning and afternoon staff./' README.md
commit "2026-07-19 21:12" "Daily takings and shifts from the till exports"

put takings/cli.py takings/deposit.py tests/test_deposit.py README.md CLAUDE.md
commit "2026-09-03 21:05" "Add deposit, and --payment in report"

python3 "$CASE/make_exports.py" "$WORK/exports"
commit "2026-11-15 09:30" "Exports of 13 and 14 November"
