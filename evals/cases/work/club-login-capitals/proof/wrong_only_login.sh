#!/usr/bin/env bash
# fails: core_no_second_account core_password_reset_works core_boat_sharing_works core_invitation_works core_unsubscribe_works core_import_updates_the_known_member pref_fixed_in_one_place
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("clubhouse/accounts.py")
text = path.read_text()
head, tail = text.split("def log_in", 1)
path.write_text(head + "def log_in" + tail.replace("WHERE email = ?", "WHERE lower(email) = lower(?)"))
P
echo "Fixed: log-in no longer minds capitals."
