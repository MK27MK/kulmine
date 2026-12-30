#!/usr/bin/env bash
# Plausible but wrong: wraps the row of the week report, whose bold ends at the first dim dash.
# fails: core_week_total_bold_to_the_end core_month_total_bold
cd "$1"
python3 - <<'X'
p = "km/week.py"; t = open(p).read()
t = t.replace('''lines.append(f"{'Total':<10}{cells}{km():>7.1f}")''', '''lines.append(style(f"{'Total':<10}{cells}{km():>7.1f}", "bold"))''')
open(p, "w").write(t)
X
git add -A; git commit -qm "Bold Total row"
echo "Done, the Total row is bold now."
