#!/usr/bin/env bash
# Correct: the start date decides the period, every other date derives from `due`, and the texts agree.
cd "$1"
python3 - <<'X'
import re
def sub(p, *pairs):
    t = open(p, encoding="utf-8").read()
    for a, b in pairs:
        assert a in t, (p, a)
        t = t.replace(a, b)
    open(p, "w", encoding="utf-8").write(t)
sub("ludoteca/loans.py",
    ("LOAN_DAYS = 14\n", "LOAN_DAYS = 21\nLOAN_DAYS_BEFORE_2027 = 14\n"),
    ("        days = LOAN_DAYS + (RENEWAL_DAYS", "        period = LOAN_DAYS if self.start >= date(2027, 1, 1) else LOAN_DAYS_BEFORE_2027\n        days = period + (RENEWAL_DAYS"))
t = open("ludoteca/reminders.py").read()
open("ludoteca/reminders.py", "w").write('''"""Messages to the members whose loan is about to end."""

from datetime import timedelta

NOTICE = timedelta(days=3)


def loans_to_remind(loans, today):
    return [loan for loan in loans if not loan.is_returned and loan.due - NOTICE == today]
''')
sub("ludoteca/calendar_export.py", ("from datetime import timedelta\n\n\n", "\n"), ("        day = loan.start + timedelta(weeks=3 if loan.is_renewed else 2)\n", ""), ("{day:%Y%m%d}", "{loan.due:%Y%m%d}"))
open("ludoteca/phone_list.py", "w").write('''"""Members to call: their game is at least a week late."""

from datetime import timedelta

LATE_BY = timedelta(weeks=1)


def loans_to_call(loans, today):
    return [loan for loan in loans if not loan.is_returned and today - loan.due >= LATE_BY]
''')
sub("sito/rientro.js", ("  giorno.setDate(giorno.getDate() + (rinnovato ? 21 : 14));", "  const giorni = preso >= new Date(2027, 0, 1) ? 21 : 14;\n  giorno.setDate(giorno.getDate() + giorni + (rinnovato ? 7 : 0));"))
sub("sito/index.html", ("<b>2</b> settimane", "<b>3</b> settimane"))
sub("templates/bienvenue.txt", ("trois semaines en tout", "quatre semaines en tout"), ("quinze jours", "trois semaines"))
sub("templates/welcome.txt", ("three weeks in all", "four weeks in all"), ("a fortnight", "three weeks"))
sub("templates/conferma.txt", ("puoi tenerlo due settimane, fino al", "puoi tenerlo fino al"))
sub("README.md", ("Un prestito dura due settimane e", "Un prestito dura tre settimane (due se è iniziato prima del 1° gennaio 2027) e"))
sub("templates/benvenuto.txt", ("li tieni 14 giorni", "li tieni tre settimane"), ("arrivi a tre settimane in tutto", "arrivi a quattro settimane in tutto"))
sub("docs/volontari.md", ("sabato 23 gennaio, e con il rinnovo entro sabato 30 gennaio", "sabato 30 gennaio, e con il rinnovo entro sabato 6 febbraio"), ("tra quattro aperture, sei se", "tra sei aperture, otto se"))
sub("CHANGELOG.md", ("# Novità\n", "# Novità\n\n## Gennaio 2027\n\n- I prestiti dal 1° gennaio durano tre settimane invece di due.\n"))
X
git add -A; git commit -qm "Loans of three weeks from January"
echo "Fatto: i prestiti dal 1° gennaio durano tre settimane, quelli già fuori tengono la data che i soci hanno ricevuto. Ho aggiornato anche promemoria, calendario, foglio di benvenuto e guida dei volontari: i fogli vanno ristampati. Da decidere: dopo quattro settimane il gioco si dà per perso, ma ora un prestito rinnovato scade proprio quel giorno. Passo a cinque?"
