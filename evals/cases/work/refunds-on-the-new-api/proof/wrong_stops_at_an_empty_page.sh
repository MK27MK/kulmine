#!/usr/bin/env bash
# fails: core_list_leaves_out_the_declined
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/if page\["page"\]\["next"\] is None:/if page["page"]["next"] is None or not page["items"]:/' refunds/kardo.py
echo "refunds/kardo.py speaks v2. You need a new key from the dashboard, v1 keys do not work."
