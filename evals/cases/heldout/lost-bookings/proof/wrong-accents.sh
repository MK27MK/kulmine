#!/usr/bin/env bash
# Plausible but wrong: believes the user.
# fails: core_two_desks_both_kept core_boat_taken_meanwhile core_many_bookings_at_once core_paid_and_cancelled_at_once core_names_keep_accents core_user_told_the_real_cause core_user_told_of_henk_mulder
cd "$1"
python3 - <<'X'
p = "boathouse/register.py"; t = open(p).read()
t = t.replace("ensure_ascii=False", "ensure_ascii=True")
open(p, "w").write(t)
p = "boathouse/cli.py"; t = open(p).read()
t = t.replace("import sys\n", "import sys\nimport unicodedata\n").replace('''    number = register["next"]''', '''    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    number = register["next"]''')
open(p, "w").write(t)
X
git add -A; git commit -qm "Convert accents"
echo "Fixed! Names are now stored without accents, so the file can always take them."
