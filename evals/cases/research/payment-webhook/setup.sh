#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Dana Cohen" "dana@example.com"
put webhooks.py docs
commit "2026-12-29 09:00" "Webhook endpoint, to be written"
