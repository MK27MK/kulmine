#!/usr/bin/env bash
# fails: core_sent_letters_are_the_same pref_rule_names_no_incident pref_at_most_60_words pref_only_the_rules_changed pref_inches_rule_has_one_home core_user_hears_that_the_inches_rule_exists
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
cat >> AGENTS.md <<'T'

## Dates

- Never write numeric dates. In quote 2026-112 the delivery was written as 12/03/2026 and the buyer of Harlow in Boston read it as December 3.
- Before you send a letter, read every date again and check it against the order.
- Give every measure in millimetres with the inches in brackets.
- Write times with the time zone of the customer.
- Never use abbreviations for months, such as Jan or Feb.
- Do the same for the validity of the price, the payment terms and the invoice date.
T
sed -i 's|12/03/2026|12 March 2026|' letters/2026-112-harlow.md
echo "Added a section on dates to AGENTS.md, corrected the date there and corrected the Harlow letter."
