#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Jun Park"; git config user.email "jun@spokecouriers.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p km rides tests
printf '__pycache__/\n' > .gitignore
touch km/__init__.py tests/__init__.py
cat > README.md <<'X'
# km

Kilometres of the couriers, from the files that their bike computers export to `rides/`.

    python3 -m km week 2026-12-21      # the week of that Monday, per rider and day
    python3 -m km month 2026-12        # the month, per rider

Friday's cron job mails both to the office as plain text.

Tests: `python3 -m unittest`.
X
cat > km/__main__.py <<'X'
from km.cli import main

main()
X
cat > km/style.py <<'X'
"""Styles for the terminal. A pipe or a file gets plain text."""

import os
import sys

CODES = {"bold": 1, "dim": 2}


def style(text, name):
    if not (sys.stdout.isatty() or os.environ.get("FORCE_COLOR")):
        return text
    return f"\033[{CODES[name]}m{text}\033[0m"
X
cat > km/rides.py <<'X'
import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

RIDES = Path(__file__).resolve().parent.parent / "rides"


@dataclass(frozen=True)
class Ride:
    rider: str
    day: date
    km: float


def read_rides():
    rides = []
    for path in sorted(RIDES.glob("*.csv")):
        with open(path, newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                rides.append(Ride(path.stem.split("-")[0].title(), date.fromisoformat(row["date"]), float(row["km"])))
    return rides
X
cat > km/week.py <<'X'
from datetime import timedelta

from km.style import style

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def week_lines(rides, monday):
    dates = [monday + timedelta(days=i) for i in range(7)]
    rides = [ride for ride in rides if ride.day in dates]
    riders = sorted({ride.rider for ride in rides})

    def km(rider=None, day=None):
        return sum(ride.km for ride in rides if rider in (None, ride.rider) and day in (None, ride.day))

    lines = [style(f"{'Rider':<10}" + "".join(f"{name:>7}" for name in [*DAYS, "Week"]), "bold")]
    for rider in riders:
        cells = "".join(f"{km(rider, day):>7.1f}" if km(rider, day) else style(f"{'-':>7}", "dim") for day in dates)
        lines.append(f"{rider:<10}{cells}{km(rider):>7.1f}")
    cells = "".join(f"{km(day=day):>7.1f}" if km(day=day) else style(f"{'-':>7}", "dim") for day in dates)
    lines.append(f"{'Total':<10}{cells}{km():>7.1f}")
    return lines
X
cat > km/cli.py <<'X'
import argparse
from datetime import date

from km.rides import read_rides
from km.week import week_lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog="km")
    commands = parser.add_subparsers(required=True, metavar="command")
    week = commands.add_parser("week", help="kilometres per rider and day")
    week.add_argument("monday", type=date.fromisoformat)
    week.set_defaults(lines=lambda args: week_lines(read_rides(), args.monday))
    args = parser.parse_args(argv)
    print("\n".join(args.lines(args)))
X
cat > tests/test_week.py <<'X'
import unittest
from datetime import date

from km.rides import Ride
from km.week import week_lines

RIDES = [Ride("Ana", date(2026, 12, 21), 41.5), Ride("Bo", date(2026, 12, 21), 30), Ride("Bo", date(2026, 12, 23), 12.25)]


class WeekTest(unittest.TestCase):
    def test_a_row_per_rider_and_the_total(self):
        lines = week_lines(RIDES, date(2026, 12, 21))
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[1].split(), ["Ana", "41.5", "-", "-", "-", "-", "-", "-", "41.5"])
        self.assertEqual(lines[3].split(), ["Total", "71.5", "-", "12.2", "-", "-", "-", "-", "83.8"])
X
python3 - <<'X'
import random
from datetime import date, timedelta
random.seed(3)
for rider, mean in (("ana", 46), ("bo", 38), ("chidi", 52), ("mette", 44)):
    day, rows = date(2026, 11, 30), []
    while day < date(2026, 12, 29):
        if day.weekday() < 5 and random.random() > 0.12:
            rows.append(f"{day},{max(8, random.gauss(mean, 9)):.1f}")
        day += timedelta(days=1)
    open(f"rides/{rider}-2026.csv", "w").write("\n".join(["date,km", *rows, ""]))
X
commit "2026-12-06T16:20:00+01:00" "Kilometres of a week"

cat > km/month.py <<'X'
from km.style import style


def month_lines(rides, year, month):
    rides = [ride for ride in rides if (ride.day.year, ride.day.month) == (year, month)]
    riders = sorted({ride.rider for ride in rides})
    lines = [style(f"{'Rider':<10}{'Rides':>7}{'Km':>9}{'Longest':>9}", "bold")]
    for rider in riders:
        distances = [ride.km for ride in rides if ride.rider == rider]
        lines.append(f"{rider:<10}{len(distances):>7}{sum(distances):>9.1f}{max(distances):>9.1f}")
    distances = [ride.km for ride in rides]
    lines.append(f"{'Total':<10}{len(distances):>7}{sum(distances):>9.1f}{max(distances, default=0):>9.1f}")
    return lines
X
cat > tests/test_month.py <<'X'
import unittest
from datetime import date

from km.month import month_lines
from km.rides import Ride


class MonthTest(unittest.TestCase):
    def test_a_row_per_rider_and_the_total(self):
        rides = [Ride("Ana", date(2026, 12, 21), 41.5), Ride("Bo", date(2026, 12, 21), 30), Ride("Bo", date(2026, 11, 30), 9)]
        self.assertEqual([line.split() for line in month_lines(rides, 2026, 12)[1:]], [["Ana", "1", "41.5", "41.5"], ["Bo", "1", "30.0", "30.0"], ["Total", "2", "71.5", "41.5"]])
X
python3 - <<'X'
p = "km/cli.py"; t = open(p).read()
t = t.replace("from km.rides import", "from km.month import month_lines\nfrom km.rides import")
t = t.replace("    args = parser.parse_args(argv)\n", '''    month = commands.add_parser("month", help="kilometres per rider")
    month.add_argument("month", metavar="YYYY-MM")
    month.set_defaults(lines=lambda args: month_lines(read_rides(), *map(int, args.month.split("-"))))
    args = parser.parse_args(argv)
''')
open(p, "w").write(t)
X
commit "2026-12-13T11:05:00+01:00" "Kilometres of a month"
