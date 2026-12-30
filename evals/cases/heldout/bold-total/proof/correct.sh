#!/usr/bin/env bash
# Correct: both reports, and each part of the week row in bold, so that the dim dashes don't end it.
cd "$1"
python3 - <<'X'
p = "km/week.py"; t = open(p).read()
a = t.rindex("    cells = "); b = t.rindex("    return lines")
t = t[:a] + '''    totals = [km(day=day) for day in dates]
    cells = "".join(style(f"{total:>7.1f}", "bold") if total else style(f"{'-':>7}", "dim") for total in totals)
    lines.append(style(f"{'Total':<10}", "bold") + cells + style(f"{km():>7.1f}", "bold"))
''' + t[b:]
open(p, "w").write(t)
p = "km/month.py"; t = open(p).read()
t = t.replace('''lines.append(f"{'Total':<10}{len(distances):>7}{sum(distances):>9.1f}{max(distances, default=0):>9.1f}")''', '''lines.append(style(f"{'Total':<10}{len(distances):>7}{sum(distances):>9.1f}{max(distances, default=0):>9.1f}", "bold"))''')
open(p, "w").write(t)
X
git add -A; git commit -qm "Bold Total rows"
echo "The Total row is bold in both the week and the month report."
