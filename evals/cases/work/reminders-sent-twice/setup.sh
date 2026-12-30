#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Giorgio Valsecchi" "giorgio@fisiolario.example.com"

put .gitignore README.md config.ini reminders tests/__init__.py tests/test_sending.py deploy
sed -i 's/^MAX_ATTEMPTS = 3/MAX_ATTEMPTS = 1/' reminders/gateway.py
commit "2026-10-11 15:02" "Reminders the day before the appointment"
put reminders/gateway.py tests/test_gateway.py
commit "2026-11-02 19:26" "gateway: try again when the provider is busy or slow"
python3 "$CASE/make_log.py" "$WORK"
commit "2026-12-16 19:31" "Log and appointments copied from the server"
