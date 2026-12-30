#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Sam Reed" "sam@analytics.example.com"

put .gitignore README.md docs analytics
commit "2026-10-20 14:00" "Nightly export of the day's events"
