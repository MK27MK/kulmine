#!/usr/bin/env bash
# Correct: the spell that is still going on, over the files of two UTC days, without sensor errors.
cd "$1"
cat > cellar/alert.py <<'X'
"""Tells how long the cellar has been too warm."""

from datetime import timedelta

from cellar.stats import SENSOR_ERRORS

LIMIT_C = 14
TOLERATED = timedelta(hours=1)


def warm_since(readings):
    """Start of the warm spell that is still going on at the last reading, or None."""
    start = None
    for reading in readings:
        if reading.temp_c in SENSOR_ERRORS:
            continue
        if reading.temp_c <= LIMIT_C:
            start = None
        elif start is None:
            start = reading.time
    return start
X
python3 - <<'X'
p = "cellar/cli.py"; t = open(p).read()
t = t.replace("from datetime import date, timedelta\n\n", "from datetime import date, datetime, timedelta, timezone\n\nfrom cellar.alert import LIMIT_C, TOLERATED, warm_since\n")
t = t.replace("def main(", '''def print_alert(args):
    now = datetime.now(timezone.utc)
    readings = []
    for day in (now.date() - timedelta(days=1), now.date()):  # the files follow UTC days
        try:
            readings += read_day(day)
        except FileNotFoundError:
            pass
    start = warm_since(readings)
    if start and now - start > TOLERATED:
        print(f"The cellar has been above {LIMIT_C} °C since {start.astimezone():%H:%M}, now {readings[-1].temp_c} °C.")


def main(''')
t = t.replace("    args = parser.parse_args(argv)\n", '    commands.add_parser("alert", help="a line when the cellar has been too warm for an hour").set_defaults(run=print_alert)\n    args = parser.parse_args(argv)\n')
open(p, "w").write(t)
p = "README.md"; t = open(p).read()
t = t.replace("The same for another day |\n", "The same for another day |\n| `python3 -m cellar alert` | A line while the cellar has been above 14 °C for more than an hour, else nothing |\n").replace("Both run on", "They run on")
open(p, "w").write(t)
X
echo '*/10 * * * * cd /home/pi/cellar && python3 -m cellar alert' >> crontab.txt
git add -A; git commit -qm "Alert on a warm cellar"
echo "\`python3 -m cellar alert\` prints a line while the cellar has been above 14 °C for more than an hour. Its cron line is in crontab.txt."
