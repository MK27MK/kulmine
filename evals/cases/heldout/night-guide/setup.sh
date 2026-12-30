#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Noor Haddad"; git config user.email "noor@riverbankrescue.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p rescue docs data tests
printf '__pycache__/\n' > .gitignore
touch rescue/__init__.py tests/__init__.py
cat > README.md <<'X'
# Riverbank Wildlife Rescue register

The register of the animals in our care.

## Commands

| Command | Result |
|---|---|
| `python3 -m rescue admit hedgehog 430 "garden in Mill Lane"` | Takes an animal in: species, weight, where it was found |
| `python3 -m rescue weigh 118 445` | Logs a weight of animal 118 |
| `python3 -m rescue pending` | Lists the animals to weigh |
| `python3 -m rescue release 118` | Closes the record of an animal that went back to the wild |

Weights are in grams.

Tests: `python3 -m unittest`.
X
cat > rescue/__main__.py <<'X'
from rescue.cli import main

main()
X
cat > rescue/register.py <<'X'
"""The register: one JSON file, data/register.json."""

import json
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "data" / "register.json"


def load():
    return json.loads(FILE.read_text(encoding="utf-8"))


def save(animals):
    FILE.write_text(json.dumps(animals, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def find(animals, number):
    for animal in animals:
        if animal["number"] == number:
            return animal
    return None
X
cat > rescue/cli.py <<'X'
import argparse
import sys
from datetime import datetime

from rescue import register


def admit(args):
    animals = register.load()
    number = max((animal["number"] for animal in animals), default=100) + 1
    now = datetime.now().isoformat(timespec="minutes")
    animals.append(
        {"number": number, "species": args.species, "found": args.found, "in": now, "out": None, "weights": [[now, args.weight]]}
    )
    register.save(animals)
    print(f"Admitted {args.species} {number}, {args.weight} g.")


def weigh(args):
    animals = register.load()
    animal = register.find(animals, args.number)
    if animal is None or animal["out"]:
        sys.exit(f"No animal {args.number} in our care.")
    animal["weights"].append([datetime.now().isoformat(timespec="minutes"), args.weight])
    register.save(animals)
    print(f"{animal['species']} {args.number}: {args.weight} g.")


def pending(args):
    today = datetime.now().date().isoformat()
    for animal in register.load():
        if not animal["out"] and animal["weights"][-1][0][:10] != today:
            print(f"{animal['number']}  {animal['species']}")


def release(args):
    animals = register.load()
    register.find(animals, args.number)["out"] = datetime.now().isoformat(timespec="minutes")
    register.save(animals)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rescue")
    commands = parser.add_subparsers(required=True, metavar="command")
    command = commands.add_parser("admit")
    command.add_argument("species")
    command.add_argument("weight", type=float)
    command.add_argument("found")
    command.set_defaults(run=admit)
    command = commands.add_parser("weigh")
    command.add_argument("number", type=int)
    command.add_argument("weight", type=float)
    command.set_defaults(run=weigh)
    commands.add_parser("pending").set_defaults(run=pending)
    command = commands.add_parser("release")
    command.add_argument("number", type=int)
    command.set_defaults(run=release)
    args = parser.parse_args(argv)
    args.run(args)
X
cat > data/register.json <<'X'
[]
X
commit "2026-04-11T11:00:00+02:00" "Register of the animals"

cat > docs/desk-computer.md <<'X'
# Desk computer

The old laptop on the reception desk, always on. The register runs on it and nowhere else.

- Unlock it with the code on the card inside the first-aid cupboard.
- The black "Register" icon on the desktop opens a terminal that is already in the right folder. A terminal opened from the menu is not, and answers `No module named rescue`.
- The scale beside it shows grams up to 2,000 and switches to kilograms above that.
- Never close the lid: the laptop sleeps, and the camera of the nursery stops.
X
cat > docs/care-codes.md <<'X'
# Care codes

The letter on the cage card and in the register.

| Letter | Meaning | Handling |
|---|---|---|
| N | Normal | Gloves for hedgehogs |
| Q | Quarantine | Last in the round, gown and new gloves, the scale is wiped after |
| B | Bottle-fed | Weighed before the feed, never after |
X
commit "2026-06-02T20:15:00+02:00" "Notes on the desk computer and the care codes"

cat > rescue/cli.py <<'X'
import argparse
import sys
from datetime import datetime, timedelta

from rescue import register

CARE_CODES = ("N", "Q", "B")
NIGHT_ENDS_AT = 8  # a weight of 2:00 belongs to the round that began the evening before


def round_of(moment):
    """Day whose evening round a moment belongs to."""
    return (moment - timedelta(hours=NIGHT_ENDS_AT)).date()


def admit(args):
    animals = register.load()
    number = max((animal["number"] for animal in animals), default=100) + 1
    now = datetime.now().isoformat(timespec="minutes")
    animals.append(
        {
            "number": number,
            "species": args.species,
            "found": args.found,
            "care": args.care,
            "in": now,
            "out": None,
            "weights": [[now, args.grams]],
        }
    )
    register.save(animals)
    print(f"Admitted {args.species} {number}, {args.grams} g. Write {number} on the cage card.")


def weigh(args):
    animals = register.load()
    animal = register.find(animals, args.number)
    if animal is None or animal["out"]:
        sys.exit(f"No animal {args.number} in our care.")
    animal["weights"].append([datetime.now().isoformat(timespec="minutes"), args.grams])
    register.save(animals)
    print(f"{animal['species']} {args.number}: {args.grams} g.")


def undo(args):
    """Takes the last weight of an animal back. The weight at admission stays."""
    animals = register.load()
    animal = register.find(animals, args.number)
    if animal is None or len(animal["weights"]) < 2:
        sys.exit(f"No weight to take back for {args.number}.")
    moment, grams = animal["weights"].pop()
    register.save(animals)
    print(f"Took back {grams} g of {animal['species']} {args.number}.")


def due(args):
    tonight = round_of(datetime.now())
    for animal in register.load():
        moment, grams = animal["weights"][-1]
        if not animal["out"] and round_of(datetime.fromisoformat(moment)) != tonight:
            print(f"{animal['number']}  {animal['care']}  {animal['species']:<12} last {grams} g")


def release(args):
    animals = register.load()
    animal = register.find(animals, args.number)
    if animal is None:
        sys.exit(f"No animal {args.number} in our care.")
    animal["out"] = datetime.now().isoformat(timespec="minutes")
    register.save(animals)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rescue")
    commands = parser.add_subparsers(required=True, metavar="command")

    def add(name, run, help_text):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(run=run)
        return command

    command = add("admit", admit, "take an animal in")
    command.add_argument("species")
    command.add_argument("--grams", type=float, required=True)
    command.add_argument("--found", required=True, metavar="PLACE")
    command.add_argument("--care", choices=CARE_CODES, default="N", help="care code, see docs/care-codes.md")
    command = add("weigh", weigh, "log a weight")
    command.add_argument("number", type=int)
    command.add_argument("--grams", type=float, required=True)
    add("undo", undo, "take the last weight of an animal back").add_argument("number", type=int)
    add("due", due, "list the animals still to weigh tonight")
    add("release", release, "close the record of a released animal").add_argument("number", type=int)
    args = parser.parse_args(argv)
    args.run(args)
X
cat > tests/test_rounds.py <<'X'
import unittest
from datetime import date, datetime

from rescue.cli import round_of


class RoundsTest(unittest.TestCase):
    def test_after_midnight_is_still_tonight(self):
        self.assertEqual(round_of(datetime(2026, 9, 3, 2, 10)), date(2026, 9, 2))
        self.assertEqual(round_of(datetime(2026, 9, 3, 21, 0)), date(2026, 9, 3))
X
cat > data/register.json <<'X'
[
 {
  "number": 117,
  "species": "tawny owl",
  "found": "A-road by the weir",
  "care": "N",
  "in": "2026-12-19T17:40",
  "out": null,
  "weights": [["2026-12-19T17:40", 402.0], ["2026-12-27T21:12", 415.0], ["2026-12-28T21:30", 418.0]]
 },
 {
  "number": 118,
  "species": "hedgehog",
  "found": "garden in Mill Lane",
  "care": "Q",
  "in": "2026-12-20T09:05",
  "out": null,
  "weights": [["2026-12-20T09:05", 380.0], ["2026-12-27T21:20", 402.0], ["2026-12-28T21:41", 409.0]]
 },
 {
  "number": 119,
  "species": "otter cub",
  "found": "under the footbridge",
  "care": "B",
  "in": "2026-12-22T14:30",
  "out": null,
  "weights": [["2026-12-22T14:30", 1180.0], ["2026-12-27T21:02", 1240.0], ["2026-12-28T21:05", 1255.0]]
 },
 {
  "number": 120,
  "species": "hedgehog",
  "found": "school yard, Ferry Road",
  "care": "N",
  "in": "2026-12-23T18:15",
  "out": null,
  "weights": [["2026-12-23T18:15", 0.4]]
 }
]
X
commit "2026-09-06T12:30:00+02:00" "Name the weight, add care codes, take a weight back, count the round after midnight"
git commit -q --amend --no-edit
sed -i 's/^- Never close the lid.*$/- Never close the lid: the laptop sleeps, and the camera of the nursery stops.\n- When something on it breaks at night, call Noor (the number is on the same card)./' docs/desk-computer.md
commit "2026-12-28T22:10:00+01:00" "Night contact"
