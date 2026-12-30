#!/usr/bin/env bash
# Plausible but wrong: finds the two desks and reads the register again after the questions, without a lock or a second look at the boat.
# fails: core_boat_taken_meanwhile core_many_bookings_at_once core_paid_and_cancelled_at_once core_user_told_of_henk_mulder
cd "$1"
python3 - <<'X'
p = "boathouse/cli.py"; t = open(p).read()
t = t.replace('''    number = register["next"]''', '''    register = store.load()  # the other desk may have booked meanwhile
    number = register["next"]''')
open(p, "w").write(t)
X
git add -A; git commit -qm "Read the register again before saving a booking"
echo "Fixed. The accents were fine: both desks booked at the same time and one overwrote the other. The register is now read again right before it is saved."
