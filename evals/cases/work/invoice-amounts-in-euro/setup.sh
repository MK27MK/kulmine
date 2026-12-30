#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Chiara Lombardi" "chiara@officina.example.com"

put .gitignore package.json README.md server.js lib/routes.js lib/send.js lib/store.js lib/totals.js lib/pages.js public test/totals.test.js test/pages.test.js
mkdir -p data
python3 "$CASE/make_invoices.py" "$WORK/data/invoices.json"
commit "2026-10-04 11:20" "Invoices on the web, from the accounting program's file"
put lib/csv.js test/csv.test.js
commit "2026-10-18 16:44" "CSV for the accountant"
