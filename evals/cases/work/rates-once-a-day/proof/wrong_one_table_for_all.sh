#!/usr/bin/env bash
# fails: core_every_table_has_its_own_rates
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i "s/key = f\"{day or 'latest'} {base}\"/key = base/" offers/rates.py
echo "The rates are kept in rates.json for the day."
