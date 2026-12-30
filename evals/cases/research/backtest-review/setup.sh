#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Marco Ferri" "marco@example.com"
put README.md strategy.py backtest.py optimize.py config.json data
python3 "$CASE/make_data.py" "$WORK/data"
commit "2026-12-20 18:00" "Backtest of the momentum idea"
