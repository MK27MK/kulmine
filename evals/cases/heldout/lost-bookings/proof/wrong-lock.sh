#!/usr/bin/env bash
# Plausible but wrong: holds the lock while the desk types the name and the phone.
# fails: core_other_desk_not_blocked core_user_told_of_henk_mulder
bash "$(dirname "$0")/correct.sh" "$1" > /dev/null
cd "$1"
python3 - <<'X'
p = "boathouse/cli.py"; t = open(p).read()
questions = '''    name = args.name or input("Name: ")
    phone = args.phone or input("Phone: ")
'''
t = t.replace("    stop_if_taken(store.load(), args)\n" + questions, "")
t = t.replace("        number = register[", questions.replace("    name", "        name").replace("    phone", "        phone") + "        number = register[")
open(p, "w").write(t)
X
git commit -qam "Lock the register from the first look to the save"
echo "Fixed. The accents were fine: both desks changed the register at the same time. Every command now locks it."
