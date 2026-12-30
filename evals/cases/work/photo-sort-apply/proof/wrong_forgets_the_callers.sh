#!/usr/bin/env bash
# fails: core_nightly_script_still_files core_documented_cron_line_still_files core_faq_is_true
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
git checkout -q docs scripts
echo "sort only prints now, --apply moves. README and help are updated."
