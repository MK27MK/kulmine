#!/usr/bin/env bash
# fails: core_forint_has_no_decimals core_refund_works core_every_currency_has_its_decimals core_repeats_with_the_same_id core_declined_refund_is_an_error
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/, "HUF"}/}/; s/uuid.uuid4().hex/str(uuid.uuid4())/' refunds/kardo.py
echo "refunds/kardo.py speaks v2. You need a new key from the dashboard, v1 keys do not work."
