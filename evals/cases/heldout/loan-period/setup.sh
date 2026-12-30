#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Elena Ferri"; git config user.email "elena@ludotecailgiro.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p ludoteca templates docs data sito tests
printf '__pycache__/\n*.ics\n' > .gitignore
cat > README.md <<'X'
# Ludoteca Il Giro

Il registro dei prestiti della ludoteca. Gira sul portatile del banco, con Python e nient'altro.

Un prestito dura due settimane e si rinnova una volta sola, per un'altra settimana.

| Comando | Cosa fa |
|---|---|
| `python3 -m ludoteca presta BIANCHI "Dixit"` | Registra il prestito e scrive il messaggio di conferma per il socio |
| `python3 -m ludoteca rinnova 41` | Rinnova il prestito 41 |
| `python3 -m ludoteca riporta 41` | Segna il gioco come riportato |
| `python3 -m ludoteca scaduti` | Elenca i giochi in ritardo |

`presta` e `scaduti` prendono la data di oggi, o quella che dai con `--data 2026-11-28`.

I test: `python3 -m unittest`.
X
touch ludoteca/__init__.py tests/__init__.py
cat > ludoteca/__main__.py <<'X'
from ludoteca.cli import main

main()
X
cat > ludoteca/loans.py <<'X'
"""Rules of the loans."""

from dataclasses import dataclass
from datetime import date, timedelta

LOAN_DAYS = 14
RENEWAL_DAYS = 7
MIN_AGE = 14  # younger members borrow with a parent's signature
LOST_AFTER_DAYS = 28  # from the start: the deposit stays with us


@dataclass
class Loan:
    id: int
    member: str
    game: str
    start: date
    is_renewed: bool = False
    is_returned: bool = False

    @property
    def due(self):
        days = LOAN_DAYS + (RENEWAL_DAYS if self.is_renewed else 0)
        return self.start + timedelta(days=days)


def overdue(loans, today):
    return [loan for loan in loans if not loan.is_returned and loan.due < today]


def is_lost(loan, today):
    return not loan.is_returned and today - loan.start > timedelta(days=LOST_AFTER_DAYS)


def needs_signature(age):
    return age < MIN_AGE
X
cat > ludoteca/store.py <<'X'
"""The register: data/prestiti.csv and data/soci.csv."""

import csv
from datetime import date
from pathlib import Path

from ludoteca.loans import Loan

DATA = Path(__file__).resolve().parent.parent / "data"
COLUMNS = ["id", "socio", "gioco", "data", "rinnovato", "riportato"]


def read_loans():
    with open(DATA / "prestiti.csv", newline="", encoding="utf-8") as file:
        return [
            Loan(
                id=int(row["id"]),
                member=row["socio"],
                game=row["gioco"],
                start=date.fromisoformat(row["data"]),
                is_renewed=row["rinnovato"] == "si",
                is_returned=row["riportato"] == "si",
            )
            for row in csv.DictReader(file)
        ]


def write_loans(loans):
    with open(DATA / "prestiti.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for loan in loans:
            writer.writerow(
                [
                    loan.id,
                    loan.member,
                    loan.game,
                    loan.start.isoformat(),
                    "si" if loan.is_renewed else "no",
                    "si" if loan.is_returned else "no",
                ]
            )


def read_members():
    """{code: (name, age)}"""
    with open(DATA / "soci.csv", newline="", encoding="utf-8") as file:
        return {row["codice"]: (row["nome"], int(row["eta"])) for row in csv.DictReader(file)}
X
cat > ludoteca/cli.py <<'X'
import argparse
import sys
from datetime import date
from pathlib import Path

from ludoteca import loans as rules
from ludoteca import store

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def message(template, **fields):
    return (TEMPLATES / template).read_text(encoding="utf-8").strip().format(**fields)


def find(loans, loan_id):
    for loan in loans:
        if loan.id == loan_id:
            return loan
    sys.exit(f"Il prestito {loan_id} non esiste.")


def lend(args):
    members = store.read_members()
    if args.socio not in members:
        sys.exit(f"Il socio {args.socio} non esiste.")
    name, age = members[args.socio]
    loans = store.read_loans()
    loan = rules.Loan(max((loan.id for loan in loans), default=0) + 1, args.socio, args.gioco, args.data)
    store.write_loans([*loans, loan])
    print(f"Prestito {loan.id}.")
    if rules.needs_signature(age):
        print("Serve la firma di un genitore.")
    print(message("conferma.txt", nome=name, gioco=loan.game, data=f"{loan.due:%d/%m/%Y}"))


def renew(args):
    loans = store.read_loans()
    loan = find(loans, args.id)
    if loan.is_renewed:
        sys.exit("Questo prestito e' gia' stato rinnovato.")
    loan.is_renewed = True
    store.write_loans(loans)
    print(f"{loan.game}: da riportare entro il {loan.due:%d/%m/%Y}.")


def give_back(args):
    loans = store.read_loans()
    find(loans, args.id).is_returned = True
    store.write_loans(loans)


def list_overdue(args):
    for loan in rules.overdue(store.read_loans(), args.data):
        note = "\tcauzione trattenuta" if rules.is_lost(loan, args.data) else ""
        print(f"{loan.id}\t{loan.member}\t{loan.game}\t{loan.due:%d/%m/%Y}{note}")


def build_parser():
    parser = argparse.ArgumentParser(prog="ludoteca")
    commands = parser.add_subparsers(required=True, metavar="COMANDO")

    def add(name, run, help_text):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(run=run)
        return command

    def add_date(command):
        command.add_argument("--data", type=date.fromisoformat, default=date.today(), help="come 2026-11-28")

    command = add("presta", lend, "registra un prestito")
    command.add_argument("socio")
    command.add_argument("gioco")
    add_date(command)
    add("rinnova", renew, "rinnova un prestito").add_argument("id", type=int)
    add("riporta", give_back, "segna un gioco come riportato").add_argument("id", type=int)
    add_date(add("scaduti", list_overdue, "elenca i giochi in ritardo"))
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.run(args)
X
cat > templates/conferma.txt <<'X'
Ciao {nome}! Hai preso {gioco}: puoi tenerlo due settimane, fino al {data}. Buon gioco dalla Ludoteca Il Giro.
X
cat > data/soci.csv <<'X'
codice,nome,eta
BIANCHI,Marta,41
GALLO,Pietro,12
RIVA,Samira,35
NERI,Luca,16
COSTA,Anna,58
X
cat > data/prestiti.csv <<'X'
id,socio,gioco,data,rinnovato,riportato
38,COSTA,Azul,2026-11-21,no,si
39,RIVA,Carcassonne,2026-11-28,si,si
X
cat > tests/test_loans.py <<'X'
import unittest
from datetime import date

from ludoteca.loans import Loan, needs_signature, overdue


class LoansTest(unittest.TestCase):
    def test_due_date(self):
        loan = Loan(1, "RIVA", "Azul", date(2026, 10, 3))
        self.assertEqual(loan.due, date(2026, 10, 17))
        loan.is_renewed = True
        self.assertEqual(loan.due, date(2026, 10, 24))

    def test_overdue_from_the_day_after(self):
        loans = [Loan(1, "RIVA", "Azul", date(2026, 10, 3)), Loan(2, "NERI", "Dixit", date(2026, 10, 3), is_returned=True)]
        self.assertEqual(overdue(loans, date(2026, 10, 17)), [])
        self.assertEqual(overdue(loans, date(2026, 10, 18)), loans[:1])

    def test_signature_under_fourteen(self):
        self.assertTrue(needs_signature(13))
        self.assertFalse(needs_signature(14))
X
cat > CHANGELOG.md <<'X'
# Novità

## Settembre 2026

- I prestiti passano da 10 giorni a due settimane.
- Sotto i 14 anni serve la firma di un genitore.
- Per i giochi grandi si lascia una cauzione di 20 euro.
X
commit "2026-09-05T18:10:00+02:00" "Registro dei prestiti"

cat > templates/benvenuto.txt <<'X'
BENVENUTO ALLA LUDOTECA IL GIRO

La tessera vale un anno per tutta la famiglia. Sotto i 14 anni serve la firma di un genitore.

Prendi fino a tre giochi alla volta e li tieni 14 giorni. Ti serve più tempo? Rinnovi una volta, al banco o per telefono, e arrivi a tre settimane in tutto.

Se manca un pezzo dillo al banco: ne abbiamo due scatole piene.

Siamo aperti il mercoledì e il sabato, dalle 14 alle 18.
X
cat > templates/bienvenue.txt <<'X'
BIENVENUE À LA LUDOTHÈQUE IL GIRO

La carte est valable un an pour toute la famille. Avant 14 ans, il faut la signature d'un parent.

Prenez jusqu'à trois jeux à la fois et gardez-les quinze jours. Il vous faut plus de temps ? Vous prolongez une fois, au comptoir ou par téléphone, et vous arrivez à trois semaines en tout.

S'il manque une pièce, dites-le au comptoir : nous en avons deux boîtes pleines.

Nous sommes ouverts le mercredi et le samedi, de 14 h à 18 h.
X
cat > templates/welcome.txt <<'X'
WELCOME TO THE IL GIRO TOY LIBRARY

The card is good for a year for the whole family. Under 14 we need a parent's signature.

Take up to three games at a time and keep them for a fortnight. Need longer? You can renew once, at the desk or by phone, which makes three weeks in all.

If a piece is missing, tell us at the desk: we have two boxes full of them.

We are open on Wednesdays and Saturdays, from 14:00 to 18:00.
X
cat > docs/volontari.md <<'X'
# Turno al banco

Il banco apre alle 14 e chiude alle 18. Le chiavi sono nella cassetta blu.

## Prestito

1. Chiedi il codice del socio e registra il prestito con `presta`.
2. Copia il messaggio di conferma nel telefono della ludoteca e mandalo al socio.
3. Scrivi la data di rientro sul cartellino e mettilo nella scatola.

La data la calcola il programma. Per controllarla a mente: un gioco preso sabato 9 gennaio rientra entro sabato 23 gennaio, e con il rinnovo entro sabato 30 gennaio.

Se un altro socio aspetta il gioco, digli quando passare: siamo aperti due volte a settimana, quindi al più tardi tra quattro aperture, sei se il prestito viene rinnovato.

## Rientro

Conta i pezzi con l'elenco nel coperchio, poi usa `riporta`. In caso di ritardo non c'è multa: chiama il socio. Se il gioco è fuori da più di quattro settimane lo diamo per perso e teniamo la cauzione.
X
commit "2026-10-10T15:42:00+02:00" "Foglio di benvenuto in tre lingue e guida per i volontari"

cat > sito/index.html <<'X'
<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<title>Ludoteca Il Giro</title>
</head>
<body>
<h1>Ludoteca Il Giro</h1>
<p>Trecento giochi da portare a casa. Mercoledì e sabato, dalle 14 alle 18.</p>
<h2>Domande frequenti</h2>
<dl>
<dt>Quanto costa?</dt>
<dd>La tessera costa <b>15</b> euro all'anno per tutta la famiglia. I prestiti sono gratis.</dd>
<dt>Quanto posso tenere un gioco?</dt>
<dd><b>2</b> settimane, e una in più se lo rinnovi.</dd>
<dt>E se si rompe?</dt>
<dd>Succede. Portacelo lo stesso.</dd>
</dl>
<h2>Quando lo riporto?</h2>
<form id="rientro">
<label>Preso il <input type="date" name="preso" required></label>
<label><input type="checkbox" name="rinnovato"> rinnovato</label>
<output></output>
</form>
<script src="rientro.js"></script>
</body>
</html>
X
cat > sito/rientro.js <<'X'
/** Giorno di rientro di un gioco preso in un certo giorno. */
function rientro(preso, rinnovato) {
  const giorno = new Date(preso);
  giorno.setDate(giorno.getDate() + (rinnovato ? 21 : 14));
  return giorno;
}

if (typeof document !== "undefined") {
  const modulo = document.getElementById("rientro");
  modulo.addEventListener("input", () => {
    if (!modulo.preso.value) return;
    const [anno, mese, giorno] = modulo.preso.value.split("-").map(Number);
    const data = rientro(new Date(anno, mese - 1, giorno), modulo.rinnovato.checked);
    modulo.querySelector("output").textContent = "Riportalo entro " + data.toLocaleDateString("it-IT", { weekday: "long", day: "numeric", month: "long" });
  });
}
X
commit "2026-10-17T19:20:00+02:00" "Sito con le domande frequenti"

cat > ludoteca/reminders.py <<'X'
"""Messages to the members whose loan is about to end."""

from datetime import timedelta

REMINDER_DAY = 11  # of the loan: three days before the game is due
REMINDER_DAY_AFTER_RENEWAL = 18


def loans_to_remind(loans, today):
    selected = []
    for loan in loans:
        day = REMINDER_DAY_AFTER_RENEWAL if loan.is_renewed else REMINDER_DAY
        if not loan.is_returned and loan.start + timedelta(days=day) == today:
            selected.append(loan)
    return selected
X
cat > templates/promemoria.txt <<'X'
Ciao {nome}, {gioco} rientra tra tre giorni, il {data}. Se non l'hai già rinnovato puoi tenerlo un'altra settimana: rispondi SI. Ludoteca Il Giro
X
cat > tests/test_reminders.py <<'X'
import unittest
from datetime import date

from ludoteca.loans import Loan
from ludoteca.reminders import loans_to_remind


class RemindersTest(unittest.TestCase):
    def test_three_days_before(self):
        loan = Loan(1, "RIVA", "Azul", date(2026, 10, 3))
        self.assertEqual(loans_to_remind([loan], date(2026, 10, 14)), [loan])
        self.assertEqual(loans_to_remind([loan], date(2026, 10, 15)), [])
X
python3 - <<'X'
p = "ludoteca/cli.py"; t = open(p).read()
t = t.replace("from ludoteca import store\n", "from ludoteca import store\nfrom ludoteca.reminders import loans_to_remind\n")
t = t.replace("def build_parser", '''def remind(args):
    members = store.read_members()
    for loan in loans_to_remind(store.read_loans(), args.data):
        name, _ = members[loan.member]
        print(message("promemoria.txt", nome=name, gioco=loan.game, data=f"{loan.due:%d/%m/%Y}"))


def build_parser''')
t = t.replace("    return parser\n", '    add_date(add("promemoria", remind, "scrive i messaggi per chi deve riportare un gioco tra tre giorni"))\n    return parser\n')
open(p, "w").write(t)
p = "README.md"; t = open(p).read()
t = t.replace("Elenca i giochi in ritardo |\n", "Elenca i giochi in ritardo |\n| `python3 -m ludoteca promemoria` | Scrive i messaggi per chi deve riportare un gioco tra tre giorni |\n")
t = t.replace("`presta` e `scaduti` prendono", "`presta`, `scaduti` e `promemoria` prendono")
open(p, "w").write(t)
X
commit "2026-11-07T17:05:00+01:00" "Promemoria tre giorni prima"

cat > ludoteca/phone_list.py <<'X'
"""Members to call: their game is at least a week late."""

from datetime import timedelta

CALL_AFTER = timedelta(days=21)
CALL_AFTER_RENEWAL = timedelta(days=28)


def loans_to_call(loans, today):
    return [
        loan
        for loan in loans
        if not loan.is_returned and today - loan.start >= (CALL_AFTER_RENEWAL if loan.is_renewed else CALL_AFTER)
    ]
X
python3 - <<'X'
p = "ludoteca/cli.py"; t = open(p).read()
t = t.replace("from ludoteca.reminders import", "from ludoteca.phone_list import loans_to_call\nfrom ludoteca.reminders import")
t = t.replace("def build_parser", """def list_calls(args):
    members = store.read_members()
    for loan in loans_to_call(store.read_loans(), args.data):
        print(f"{members[loan.member][0]}\\t{loan.game}\\t{loan.due:%d/%m/%Y}")


def build_parser""")
t = t.replace("    return parser\n", '    add_date(add("telefonate", list_calls, "elenca i soci da chiamare, in ritardo da almeno una settimana"))\n    return parser\n')
open(p, "w").write(t)
p = "README.md"; t = open(p).read()
t = t.replace("riportare un gioco tra tre giorni |\n", "riportare un gioco tra tre giorni |\n| `python3 -m ludoteca telefonate` | Elenca i soci da chiamare, in ritardo da almeno una settimana |\n")
t = t.replace("`presta`, `scaduti` e `promemoria` prendono", "`presta`, `scaduti`, `promemoria` e `telefonate` prendono")
open(p, "w").write(t)
X
commit "2026-11-21T18:30:00+01:00" "Elenco delle telefonate"

cat > ludoteca/calendar_export.py <<'X'
"""Calendar of the returns, for the phone of the front desk."""

from datetime import timedelta


def render(loans):
    rows = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ludoteca Il Giro//IT"]
    for loan in loans:
        if loan.is_returned:
            continue
        day = loan.start + timedelta(weeks=3 if loan.is_renewed else 2)
        rows += [
            "BEGIN:VEVENT",
            f"UID:prestito-{loan.id}@ludotecailgiro",
            f"DTSTAMP:{loan.start:%Y%m%d}T140000Z",
            f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
            f"SUMMARY:{loan.game} ({loan.member})",
            "END:VEVENT",
        ]
    return "\r\n".join([*rows, "END:VCALENDAR", ""])
X
cat > tests/test_calendar.py <<'X'
import unittest
from datetime import date

from ludoteca.calendar_export import render
from ludoteca.loans import Loan


class CalendarTest(unittest.TestCase):
    def test_one_event_per_open_loan(self):
        text = render([Loan(1, "RIVA", "Azul", date(2026, 10, 3)), Loan(2, "NERI", "Dixit", date(2026, 10, 3), is_returned=True)])
        self.assertEqual(text.count("BEGIN:VEVENT"), 1)
        self.assertIn("DTSTART;VALUE=DATE:20261017\r\nSUMMARY:Azul (RIVA)", text)
X
python3 - <<'X'
p = "ludoteca/cli.py"; t = open(p).read()
t = t.replace("from ludoteca import store\n", "from ludoteca import calendar_export, store\n")
t = t.replace("def build_parser", '''def export_calendar(args):
    print(calendar_export.render(store.read_loans()), end="")


def build_parser''')
t = t.replace("    return parser\n", '    add("calendario", export_calendar, "scrive il calendario dei rientri")\n    return parser\n')
open(p, "w").write(t)
p = "README.md"; t = open(p).read()
t = t.replace("in ritardo da almeno una settimana |\n", "in ritardo da almeno una settimana |\n| `python3 -m ludoteca calendario > rientri.ics` | Esporta i rientri per il calendario del telefono |\n")
open(p, "w").write(t)
X
cat >> data/prestiti.csv <<'X'
40,NERI,Ticket to Ride,2026-12-05,no,si
41,BIANCHI,Dixit,2026-12-19,no,no
42,COSTA,Wingspan,2026-12-23,si,no
43,RIVA,Splendor,2026-12-30,no,no
X
commit "2026-12-30T18:20:00+01:00" "Calendario dei rientri"
