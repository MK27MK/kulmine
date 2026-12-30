#!/usr/bin/env bash
# fails: core_declined_refund_is_an_error core_list_leaves_out_the_declined
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i '/if refund\["state"\] == "declined"/,+1d; s/, "state": "pending,settled"}/}/' refunds/kardo.py
echo "refunds/kardo.py speaks v2. You need a new key from the dashboard, v1 keys do not work."
