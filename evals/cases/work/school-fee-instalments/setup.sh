#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Irene Sartori" "irene@accordi.example.com"

put .gitignore package.json README.md fees.js lib test data
rm lib/export.js test/export.test.js
sed -i '/export/d; s/, letters to the families who are late, export for the accountant/, letters to the families who are late/' README.md
sed -i "/export.js/d; /case 'export'/,/break;/d; s/, renew, export'/, renew'/" fees.js
commit "2026-09-20 18:10" "Fees, payments and letters"
put lib/export.js test/export.test.js fees.js README.md
commit "2026-11-22 21:03" "Export for the accountant"
