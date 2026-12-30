#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Davide Moretti" "davide@rowing.example.com"

put .gitignore README.md clubhouse/__init__.py clubhouse/database.py clubhouse/passwords.py clubhouse/accounts.py clubhouse/password_reset.py \
    tests/__init__.py tests/test_accounts.py tests/test_password_reset.py
commit "2026-02-08 16:20" "Accounts: sign-up, log-in and password reset"
put clubhouse/boats.py tests/test_boats.py clubhouse/invitations.py tests/test_invitations.py
commit "2026-03-01 18:02" "Boats shared by a crew, invitations for guests"
put clubhouse/newsletter.py tests/test_newsletter.py clubhouse/import_members.py tests/test_import_members.py data
commit "2026-04-12 11:45" "Newsletter recipients and import of the federation's list"
put clubhouse/web.py clubhouse/__main__.py
commit "2026-05-03 10:30" "Web forms"
