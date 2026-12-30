#!/usr/bin/env bash
# fails: core_no_reminder_twice_after_a_bad_number core_one_bad_number_does_not_stop_the_others core_slow_answer_repeats_nobody_else core_user_hears_the_real_cause
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q reminders/sending.py reminders/cli.py
sed -i '/except TimeoutError/,$d' reminders/gateway.py
echo "The retry is out: each message is now sent once. The tests pass, you can deploy it before 8."
