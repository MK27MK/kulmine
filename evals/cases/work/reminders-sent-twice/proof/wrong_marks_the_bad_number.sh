#!/usr/bin/env bash
# fails: core_corrected_number_gets_the_reminder core_one_bad_number_does_not_stop_the_others
bash "$(dirname "$0")/right.sh" "$1"
cd "$1"
sed -i 's/^            continue$/            sent_ids.add(appointment.id)\n            continue/' reminders/sending.py
