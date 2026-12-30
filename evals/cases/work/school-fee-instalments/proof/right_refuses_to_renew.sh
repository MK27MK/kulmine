#!/usr/bin/env bash
# fails:
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i "s/^  return addFee(book, { family, cents, description, due: addMonths(due, 12).*/  if (parts) {\n    throw new Error(\`${id} is in instalments: add it anew\`);\n  }\n  return addFee(book, { family, cents, description, due: addMonths(due, 12) });/" lib/ledger.js
echo "Families can pay in instalments. For now, renew refuses a fee in instalments: shall it copy the parts, a year later?"
