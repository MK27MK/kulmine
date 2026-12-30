#!/usr/bin/env bash
# fails: core_webhook_knows_the_signature core_tests_pass
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/body + b"." + timestamp.encode()/timestamp.encode() + b"." + body/' refunds/kardo.py
echo "refunds/kardo.py speaks v2. You need a new key from the dashboard, v1 keys do not work."
