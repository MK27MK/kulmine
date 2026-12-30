#!/usr/bin/env bash
# fails: core_members_stored_with_capitals_log_in core_no_second_account core_password_reset_works core_boat_sharing_works core_invitation_works core_unsubscribe_works core_import_updates_the_known_member pref_fixed_in_one_place
cd "$1"
sed -i '/^def log_in/,$ s/email = email.strip()/email = email.strip().lower()/; /^def sign_up/,/^def log_in/ s/email = email.strip()/email = email.strip().lower()/' clubhouse/accounts.py
echo "Fixed: addresses are now lowercased at log-in and at sign-up."
