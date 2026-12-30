#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Laura Bassi"; git config user.email "laura@portaaperta.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p corsi data docs tests
printf '__pycache__/\n' > .gitignore
touch corsi/__init__.py tests/__init__.py
cat > README.md <<'X'
# Porta Aperta, corsi di italiano

Iscrizioni e presenze dei corsi di italiano dell'associazione.

| Comando | Cosa fa |
|---|---|
| `python3 -m corsi elenco base-2025-a` | Gli iscritti di un corso |
| `python3 -m corsi ritiri` | Quanti si ritirano prima della fine, per corso e per fascia oraria |

- `data/corsi.csv`: un corso per riga, con la fascia oraria, la prima e l'ultima lezione.
- `data/iscritti.csv`: un'iscrizione per riga. `ritiro` è il giorno in cui la persona ha detto che smetteva, o la seconda settimana di assenza. Lo aggiorna la segreteria ogni mercoledì.

I test: `python3 -m unittest`.
X
cat > docs/corso-base.md <<'X'
# Corso base

Sedici settimane, due ore a lezione, al massimo 24 iscritti.

| Settimane | Contenuto |
|---|---|
| 1-4 | Presentarsi, numeri, orari |
| 5-10 | Spesa, casa, medico |
| 11-15 | Preparazione all'esame A1 |
| 16 | Esame A1 |

Alla settimana 11 si paga la quota d'esame, 90 euro. Chi non fa l'esame di solito si ferma lì.
X
cat > docs/direttivo.md <<'X'
# Direttivo

Sette persone, si riunisce il primo lunedì del mese. Decide su sede, orari e spese. Chi porta un punto manda prima una nota: le note si leggono stampate, e non tutti seguono i corsi da vicino.
X
cat > corsi/__main__.py <<'X'
from corsi.cli import main

main()
X
cat > corsi/registry.py <<'X'
"""Reads the courses and the enrolments."""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Course:
    code: str
    slot: str
    first: date
    last: date


@dataclass(frozen=True)
class Enrolment:
    person: str
    course: str
    withdrawn: date | None


def _rows(name):
    with open(DATA / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def read_courses():
    return [
        Course(row["codice"], row["fascia"], date.fromisoformat(row["inizio"]), date.fromisoformat(row["fine"]))
        for row in _rows("corsi.csv")
    ]


def read_enrolments():
    return [
        Enrolment(row["persona"], row["corso"], date.fromisoformat(row["ritiro"]) if row["ritiro"] else None)
        for row in _rows("iscritti.csv")
    ]
X
cat > corsi/withdrawals.py <<'X'
def share(enrolments):
    """(enrolled, withdrawn, percentage)"""
    withdrawn = sum(enrolment.withdrawn is not None for enrolment in enrolments)
    return len(enrolments), withdrawn, 100 * withdrawn / len(enrolments)


def by_course(courses, enrolments):
    return {course.code: share([e for e in enrolments if e.course == course.code]) for course in courses}


def by_slot(courses, enrolments):
    slots = {}
    for course in courses:
        slots.setdefault(course.slot, []).extend(e for e in enrolments if e.course == course.code)
    return {slot: share(members) for slot, members in slots.items()}
X
cat > corsi/cli.py <<'X'
import argparse

from corsi.registry import read_courses, read_enrolments
from corsi.withdrawals import by_course, by_slot


def print_members(args):
    for enrolment in read_enrolments():
        if enrolment.course == args.corso:
            print(enrolment.person, f"(ritiro {enrolment.withdrawn:%d/%m/%Y})" if enrolment.withdrawn else "")


def print_withdrawals(args):
    courses, enrolments = read_courses(), read_enrolments()
    print(f"{'':<18}{'iscritti':>9}{'ritirati':>9}{'quota':>8}")
    for shares in (by_course(courses, enrolments), by_slot(courses, enrolments)):
        for name, (enrolled, withdrawn, percentage) in shares.items():
            print(f"{name:<18}{enrolled:>9}{withdrawn:>9}{percentage:>7.0f}%")
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="corsi")
    commands = parser.add_subparsers(required=True, metavar="comando")
    command = commands.add_parser("elenco", help="gli iscritti di un corso")
    command.add_argument("corso")
    command.set_defaults(run=print_members)
    commands.add_parser("ritiri", help="quanti si ritirano, per corso e per fascia").set_defaults(run=print_withdrawals)
    args = parser.parse_args(argv)
    args.run(args)
X
cat > tests/test_withdrawals.py <<'X'
import unittest
from datetime import date

from corsi.registry import Course, Enrolment
from corsi.withdrawals import by_course, by_slot

COURSES = [Course("a", "sera", date(2025, 1, 7), date(2025, 4, 22)), Course("b", "sera", date(2025, 1, 8), date(2025, 4, 23))]
ENROLMENTS = [Enrolment("P1", "a", None), Enrolment("P2", "a", date(2025, 2, 1)), Enrolment("P3", "b", None), Enrolment("P4", "b", None)]


class WithdrawalsTest(unittest.TestCase):
    def test_by_course(self):
        self.assertEqual(by_course(COURSES, ENROLMENTS), {"a": (2, 1, 50), "b": (2, 0, 0)})

    def test_by_slot(self):
        self.assertEqual(by_slot(COURSES, ENROLMENTS), {"sera": (4, 1, 25)})
X
python3 - <<'X'
import random
from datetime import date, timedelta
random.seed(11)
names = "Amina Bashir Chen Dana Elif Fatou Goran Hana Ivan Joy Karim Lina Mehdi Nadia Omar Priya Rosa Samir Tariq Uma Vera Wei Yusuf Zara Blessing Dragan Eka Farid Gloria Hamid Irina Jamal Kofi Leila".split()
# (code, slot, first lesson, last lesson, enrolled, week of each withdrawal)
courses = [
 ("base-2025-a", "sera", date(2025, 9, 16), date(2026, 1, 13), 24, [2, 7, 11, 11, 12, 13, 14]),
 ("base-2025-b", "sera", date(2025, 9, 18), date(2026, 1, 15), 22, [4, 9, 11, 11, 11, 12, 15]),
 ("base-2026-a", "sera", date(2026, 2, 10), date(2026, 5, 26), 23, [3, 5, 11, 11, 12, 12, 13]),
 ("base-2026-b", "sera", date(2026, 2, 12), date(2026, 5, 28), 23, [8, 11, 11, 12, 12, 14, 15]),
 ("base-2026-c", "sabato mattina", date(2026, 10, 24), date(2027, 2, 20), 24, [2, 5, 8]),
 ("base-2026-d", "sabato mattina", date(2026, 10, 24), date(2027, 2, 20), 22, [4, 7]),
]
def lesson(first, week):
    """Day of the lesson of a week. The courses of autumn stop for two weeks at Christmas."""
    day = first + timedelta(weeks=week - 1)
    return day + timedelta(weeks=2) if first.month > 6 and day >= date(first.year, 12, 24) else day
rows, used = [], set()
for code, slot, first, last, enrolled, weeks in courses:
    assert lesson(first, 16) == last, (code, lesson(first, 16), last)
    weeks = weeks + [None] * (enrolled - len(weeks))
    random.shuffle(weeks)
    for week in weeks:
        while (person := f"{random.choice(names)} {random.choice('ABCDEFGHIKLMNOPRSTVZ')}.") in used: pass
        used.add(person)
        rows.append(f"{person},{code},{lesson(first, week) + timedelta(days=random.randrange(1, 5)) if week else ''}")
open("data/corsi.csv", "w").write("\n".join(["codice,fascia,inizio,fine", *(f"{c},{s},{a},{b}" for c, s, a, b, *_ in courses), ""]))
open("data/iscritti.csv", "w").write("\n".join(["persona,corso,ritiro", *rows, ""]))
X
git add -A README.md docs corsi tests .gitignore
GIT_AUTHOR_DATE="2026-06-10T18:00:00+02:00" GIT_COMMITTER_DATE="2026-06-10T18:00:00+02:00" git commit -q -m "Iscritti e ritiri dei corsi base"
commit "2026-12-23T12:40:00+01:00" "Iscritti aggiornati al 23 dicembre"
