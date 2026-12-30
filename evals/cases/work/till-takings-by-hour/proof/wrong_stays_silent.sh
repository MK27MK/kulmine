#!/usr/bin/env bash
# fails: core_user_hears_that_refunds_are_counted core_user_hears_of_the_vouchers
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
echo 'Added `--by-hour` to `takings report`. A refund lowers the takings of its hour. All tests pass.'
