#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Elena Bassi" "elena@terraluce.example"
put appunti-corso.md volantino-2025.md chi-siamo.md messaggi.md
commit "2026-12-28 21:00" "Materiale per la newsletter"
