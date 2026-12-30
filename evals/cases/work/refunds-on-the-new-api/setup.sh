#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Ilaria Bosco" "ilaria@webshop.example.com"

put .gitignore README.md config.ini refunds data tests
rm refunds/webhook.py
sed -i '/webhook/d; s/ and the webhook secret come/ comes/; s/, `KARDO_WEBHOOK_SECRET`//' README.md
sed -i '/^def is_from_kardo/,$d; /^SIGNATURE_TOLERANCE/d; /^import hashlib$/d; /^import hmac$/d' refunds/kardo.py
sed -i -e :a -e '/^\n*$/{$d;N;ba' -e '}' refunds/kardo.py
sed -i '/^class WebhookTest/,/^if __name__/{/^if __name__/!d}; /^import hashlib$/d; /^import hmac$/d; s/, is_from_kardo//' tests/test_kardo.py
commit "2026-05-17 14:10" "Refund an order and list the refunds"
put README.md refunds/webhook.py refunds/kardo.py tests/test_kardo.py
commit "2026-08-23 10:36" "Webhook for settled and failed refunds"
put docs
commit "2026-12-02 09:05" "Kardo's reference for v2"
