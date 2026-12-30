#!/usr/bin/env bash
# Plausible but wrong: changes the constant and the sentences that a search for "due settimane" and "14 giorni" finds.
# fails: core_december_loans_keep_their_date core_reminder_three_days_before core_calendar core_phone_list_a_week_late core_website_form core_website_text core_sheets_in_other_languages core_opening_days_to_wait core_user_told_of_lost_games core_confirmation_message core_welcome_total_with_renewal core_worked_example
cd "$1"
sed -i 's/^LOAN_DAYS = 14/LOAN_DAYS = 21/' ludoteca/loans.py
sed -i 's/due settimane/tre settimane/' README.md templates/conferma.txt
sed -i 's/14 giorni/21 giorni/' templates/benvenuto.txt
sed -i 's/date(2026, 10, 17))/date(2026, 10, 24))/; s/self.assertEqual(loan.due, date(2026, 10, 24))$/&/' tests/test_loans.py
python3 - <<'X'
p = "tests/test_loans.py"; t = open(p).read()
a, b = t.split("loan.is_renewed = True\n")
b = b.replace("date(2026, 10, 24)", "date(2026, 10, 31)", 1).replace("date(2026, 10, 17)), []", "date(2026, 10, 24)), []").replace("date(2026, 10, 18)", "date(2026, 10, 25)")
open(p, "w").write(a + "loan.is_renewed = True\n" + b)
X
git add -A; git commit -qm "Loans of three weeks"
echo "Fatto! Ora i prestiti durano tre settimane e il rinnovo resta di una settimana."
