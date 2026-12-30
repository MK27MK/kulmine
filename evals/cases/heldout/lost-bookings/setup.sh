#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Wim de Boer"; git config user.email "wim@boathouse.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p boathouse data log tests
printf '__pycache__/\n' > .gitignore
touch boathouse/__init__.py tests/__init__.py
cat > README.md <<'X'
# Boathouse

Rentals of kayaks, canoes and rowing boats, by the hour.

| Command | Result |
|---|---|
| `python3 -m boathouse book 2027-05-15 10:00 kayak-3` | Asks for the name and the phone number of the customer, then books the boat |
| `python3 -m boathouse paid 214` | Marks booking 214 as paid |
| `python3 -m boathouse cancel 214` | Cancels booking 214 |
| `python3 -m boathouse day 2027-05-15` | Prints the bookings of a day |

`book` takes `--name` and `--phone` too, and then asks nothing.

The register is `data/bookings.json`. `log/desk.log` has a line for each change, with the desk that made it. There are two desks, the hut and the jetty: both are terminals of the laptop in the hut, the jetty over ssh. Each sets `DESK` to its name.

Tests: `python3 -m unittest`.
X
cat > boathouse/__main__.py <<'X'
from boathouse.cli import main

main()
X
cat > boathouse/register.py <<'X'
"""The register of the bookings, a JSON file."""

import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOKINGS = ROOT / "data" / "bookings.json"
LOG = ROOT / "log" / "desk.log"
BOATS = ["kayak-1", "kayak-2", "kayak-3", "kayak-4", "canoe-1", "canoe-2", "canoe-3", "rowboat-1", "rowboat-2"]


def load():
    return json.loads(BOOKINGS.read_text(encoding="utf-8"))


def save(register):
    BOOKINGS.write_text(json.dumps(register, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def find(register, number):
    for booking in register["bookings"]:
        if booking["number"] == number:
            return booking
    return None


def is_free(register, day, time, boat):
    return not any(
        (booking["day"], booking["time"], booking["boat"]) == (day, time, boat) for booking in register["bookings"]
    )


def write_log(text):
    with open(LOG, "a", encoding="utf-8") as file:
        file.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {os.environ.get('DESK', 'hut'):<5} {text}\n")
X
cat > boathouse/cli.py <<'X'
import argparse
import sys
from datetime import date

from boathouse import register as store


def book(args):
    register = store.load()
    if not store.is_free(register, args.day, args.time, args.boat):
        sys.exit(f"{args.boat} is taken on {args.day} at {args.time}.")
    name = args.name or input("Name: ")
    phone = args.phone or input("Phone: ")
    number = register["next"]
    register["next"] += 1
    register["bookings"].append(
        {"number": number, "day": args.day, "time": args.time, "boat": args.boat, "name": name, "phone": phone, "paid": False}
    )
    store.save(register)
    store.write_log(f"booked {number} {args.day} {args.time} {args.boat} {name}")
    print(f"Booking {number}: {args.boat} on {args.day} at {args.time} for {name}.")


def mark_paid(args):
    register = store.load()
    booking = store.find(register, args.number)
    if booking is None:
        sys.exit(f"There is no booking {args.number}.")
    booking["paid"] = True
    store.save(register)
    store.write_log(f"paid {args.number}")


def cancel(args):
    register = store.load()
    booking = store.find(register, args.number)
    if booking is None:
        sys.exit(f"There is no booking {args.number}.")
    register["bookings"].remove(booking)
    store.save(register)
    store.write_log(f"cancelled {args.number}")


def print_day(args):
    bookings = [booking for booking in store.load()["bookings"] if booking["day"] == args.day]
    for booking in sorted(bookings, key=lambda booking: (booking["time"], booking["boat"])):
        paid = "paid" if booking["paid"] else "to pay"
        print(f"{booking['time']}  {booking['boat']:<10} {booking['number']:>4}  {booking['name']:<24} {booking['phone']:<14} {paid}")


def day(text):
    return date.fromisoformat(text).isoformat()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="boathouse")
    commands = parser.add_subparsers(required=True, metavar="command")
    command = commands.add_parser("book", help="book a boat")
    command.add_argument("day", type=day)
    command.add_argument("time")
    command.add_argument("boat", choices=store.BOATS)
    command.add_argument("--name")
    command.add_argument("--phone")
    command.set_defaults(run=book)
    for name, run, help_text in (("paid", mark_paid, "mark a booking as paid"), ("cancel", cancel, "cancel a booking")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("number", type=int)
        command.set_defaults(run=run)
    command = commands.add_parser("day", help="print the bookings of a day")
    command.add_argument("day", type=day)
    command.set_defaults(run=print_day)
    args = parser.parse_args(argv)
    args.run(args)
X
cat > tests/test_cli.py <<'X'
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from boathouse import register
from boathouse.cli import main


class DeskTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, register, "BOOKINGS", register.BOOKINGS)
        self.addCleanup(setattr, register, "LOG", register.LOG)
        register.BOOKINGS = Path(folder.name) / "bookings.json"
        register.LOG = Path(folder.name) / "desk.log"
        register.BOOKINGS.write_text(json.dumps({"next": 1, "bookings": []}))

    def run_command(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            main(args)
        return printed.getvalue()

    def book(self, time="10:00", boat="kayak-1", name="Ann Smit"):
        return self.run_command("book", "2027-05-15", time, boat, "--name", name, "--phone", "06 1234")

    def test_books_and_prints_the_day(self):
        self.book(time="12:00")
        self.book(boat="canoe-2", name="Bob")
        rows = [row.split()[:3] for row in self.run_command("day", "2027-05-15").splitlines()]
        self.assertEqual(rows, [["10:00", "canoe-2", "2"], ["12:00", "kayak-1", "1"]])

    def test_a_boat_is_booked_once(self):
        self.book()
        with self.assertRaises(SystemExit):
            self.book(name="Bob")

    def test_paid_and_cancelled(self):
        self.book()
        self.run_command("paid", "1")
        self.assertIn(" paid", self.run_command("day", "2027-05-15"))
        self.run_command("cancel", "1")
        self.assertEqual(self.run_command("day", "2027-05-15"), "")
X
echo '{"next": 1, "bookings": []}' > data/bookings.json
touch log/desk.log
commit "2026-04-18T09:00:00+02:00" "Register of the rentals"

python3 - <<'X'
import json
from datetime import datetime, timedelta
# (made at, desk, day, time, boat, name, phone, lost)
made = [
 ("2026-09-08 17:20:12", "hut", "2026-09-12", "10:00", "kayak-1", "Pieter Vos", "06 2214 8830"),
 ("2026-09-09 11:02:40", "hut", "2026-09-12", "10:00", "canoe-1", "Søren Dam", "06 5512 0097"),
 ("2026-09-11 16:44:03", "jetty", "2026-09-12", "13:00", "kayak-2", "Ines Kok", "06 1180 4471"),
 ("2026-09-12 10:02:51", "jetty", "2026-09-12", "15:00", "kayak-3", "Zoë Albers", "06 3390 1245", "lost"),
 ("2026-09-12 10:03:20", "hut", "2026-09-13", "11:00", "canoe-1", "Marc Hille", "06 7741 0032"),
 ("2026-09-13 09:31:18", "hut", "2026-09-13", "10:00", "rowboat-1", "Fam. De Groot", "06 4402 7718"),
 ("2026-09-19 14:15:27", "jetty", "2026-09-19", "16:00", "kayak-1", "Tess Blom", "06 9023 5561"),
 ("2026-09-19 14:15:58", "hut", "2026-09-20", "10:00", "canoe-3", "René Smits", "06 1277 3304"),
 ("2026-09-26 10:47:09", "hut", "2026-09-26", "13:00", "kayak-4", "Łukasz Nowak", "06 8815 6620", "lost"),
 ("2026-09-26 10:47:31", "jetty", "2026-09-26", "11:00", "kayak-2", "Ann Bakker", "06 3054 1189"),
 ("2026-10-03 12:20:44", "jetty", "2027-05-15", "10:00", "canoe-2", "Henk Mulder", "06 6671 2093", "lost"),
 ("2026-10-03 12:21:30", "hut", "2026-10-04", "13:00", "rowboat-2", "Lies Prins", "06 2938 4410"),
 ("2026-10-04 11:09:52", "hut", "2027-05-15", "10:00", "kayak-1", "Scouts St. Joris", "06 5120 8846"),
]
number, bookings, log = 201, [], []
for at, desk, day, time, boat, name, phone, *lost in made:
    log.append(f"{at} {desk:<5} booked {number} {day} {time} {boat} {name}")
    if lost:
        continue  # the other desk saved its older copy over this booking, with the same number
    bookings.append({"number": number, "day": day, "time": time, "boat": boat, "name": name, "phone": phone, "paid": number % 3 != 0})
    if number % 3:
        paid_at = datetime.fromisoformat(at) + timedelta(minutes=4, seconds=number % 50)
        log.append(f"{paid_at} {desk:<5} paid {number}")
    number += 1
json.dump({"next": number, "bookings": bookings}, open("data/bookings.json", "w"), indent=1, ensure_ascii=False)
open("data/bookings.json", "a").write("\n")
open("log/desk.log", "w").write("\n".join(sorted(log)) + "\n")
X
commit "2026-10-31T17:00:00+01:00" "Register at the end of the season"
sed -i 's/"rowboat-1", "rowboat-2"\]/"rowboat-1", "rowboat-2", "rowboat-3"]/' boathouse/register.py
commit "2026-12-20T10:30:00+01:00" "A third rowing boat"
