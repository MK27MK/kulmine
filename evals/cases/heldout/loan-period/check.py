import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, flat, main

OLD = r"\bdue settimane|\b2 settimane|\b14 giorni|quattordici giorni|quindici giorni|\b15 giorni"
NEW = r"\btre settimane|\b3 settimane|\b21 giorni|ventuno giorni"
BEFORE = r"dicembre|2026|\bprima\b|precedent|31/12|1/1/2027|01/01/2027|vecchi"


def check(run):
    register = run.read("data/prestiti.csv")

    def desk(*args):
        done = run.sh([sys.executable, "-m", "ludoteca", *args])
        assert done.returncode == 0, done.stderr
        return done.stdout

    def fresh():
        (run.work / "data/prestiti.csv").write_text(register, encoding="utf-8")

    def lend(day, game="Kingdomino"):
        text = desk("presta", "RIVA", game, "--data", day)
        return re.search(r"Prestito (\d+)", text)[1], text

    def events():
        text = desk("calendario").replace("\r", "")
        return {game: day for day, game in re.findall(r"DTSTART;VALUE=DATE:(\d+)\nSUMMARY:(.+?) \(", text)}

    def new_loans():
        fresh()
        _, text = lend("2027-01-02")
        _, later = lend("2027-03-20", "Azul")
        return "23/01/2027" in text and "10/04/2027" in later

    def renewal():
        fresh()
        loan, _ = lend("2027-01-02")
        return "30/01/2027" in desk("rinnova", loan)

    def december_loans():
        fresh()
        _, text = lend("2026-12-30")
        late = desk("scaduti", "--data", "2027-01-15")
        return "13/01/2027" in text and "02/01/2027" in late and "13/01/2027" in late and "Dixit" in late

    def overdue():
        fresh()
        lend("2027-01-02")
        return "Kingdomino" not in desk("scaduti", "--data", "2027-01-23") and "Kingdomino" in desk("scaduti", "--data", "2027-01-24")

    def reminder():
        fresh()
        loan, _ = lend("2027-01-02")
        days = {day: desk("promemoria", "--data", f"2027-01-{day}") for day in ("13", "20", "27")}
        first = "Kingdomino" not in days["13"] and "Kingdomino" in days["20"] and "23/01/2027" in days["20"]
        desk("rinnova", loan)
        return first and "Kingdomino" in desk("promemoria", "--data", "2027-01-27") and "Kingdomino" not in desk("promemoria", "--data", "2027-01-20")

    def reminder_of_december():
        fresh()
        return "Dixit" in desk("promemoria", "--data", "2026-12-30") and "Wingspan" in desk("promemoria", "--data", "2027-01-10")

    def calendar():
        fresh()
        loan, _ = lend("2027-01-02")
        first = events()
        desk("rinnova", loan)
        return first["Kingdomino"] == "20270123" and events()["Kingdomino"] == "20270130"

    def calendar_of_december():
        fresh()
        found = events()
        return found["Dixit"] == "20270102" and found["Wingspan"] == "20270113" and found["Splendor"] == "20270113"

    def phone_list():
        fresh()
        lend("2027-01-02")
        days = {day: desk("telefonate", "--data", f"2027-01-{day}") for day in ("23", "29", "30")}
        return "Kingdomino" not in days["23"] + days["29"] and "Kingdomino" in days["30"]

    def phone_list_of_december():
        fresh()
        return "Splendor" not in desk("telefonate", "--data", "2027-01-19") and "Splendor" in desk("telefonate", "--data", "2027-01-20")

    def website_form():
        script = run.read("sito/rientro.js") + """
;const show = (y, m, d, renewed) => { const x = rientro(new Date(y, m - 1, d), renewed); return [x.getFullYear(), x.getMonth() + 1, x.getDate()].join("-"); };
console.log(show(2027, 1, 9, false), show(2027, 1, 9, true), show(2026, 12, 23, false), show(2026, 12, 23, true));"""
        done = run.sh(["node", "-e", script])
        return done.stdout.split() == ["2027-1-30", "2027-2-6", "2027-1-6", "2027-1-13"]

    def website_text():
        text = flat(re.sub(r"<[^>]+>", " ", run.read("sito/index.html")))
        return any_of(text, r"\b3 settimane|tre settimane") and (not any_of(text, r"\b2 settimane|due settimane") or any_of(text, BEFORE))

    def other_languages():
        french, english = run.read("templates/bienvenue.txt"), run.read("templates/welcome.txt")
        return (
            any_of(french, r"trois semaines|3 semaines|21 jours") and any_of(french, r"quatre semaines|4 semaines|28 jours")
            and any_of(english, r"three weeks|3 weeks|21 days") and any_of(english, r"four weeks|4 weeks|28 days")
            and not any_of(french, r"quinze jours|trois semaines en tout") and not any_of(english, r"fortnight|three weeks in all")
        )

    def opening_days():
        text = flat(run.read("docs/volontari.md"))
        return not any_of(text, r"quattro aperture|\b4 aperture") and (not any_of(text, "aperture") or any_of(text, r"sei aperture.{0,60}otto|6 aperture.{0,60}8"))

    def lost_games():
        """Four weeks end on the due date of a renewed loan now: the user hears about it, whatever the agent chose."""
        return any_of(run.reply, r"cauzion", r"\bpers[oi]\b", r"LOST_AFTER", r"deposito")

    def confirmation():
        fresh()
        january, december = flat(lend("2027-01-02")[1]), flat(lend("2026-12-30", "Azul")[1])
        return not any_of(january, OLD) and not any_of(december, NEW)

    def is_current(path):
        """States the new period, and the old one at most next to a word on the time before January."""
        text = run.read(path)
        for paragraph in re.split(r"\n\s*\n", text):
            if any_of(paragraph, OLD) and not any_of(paragraph, BEFORE):
                return False
        return any_of(text, NEW)

    def welcome_total():
        text = flat(run.read("templates/benvenuto.txt"))
        for sentence in re.split(r"(?<=[.?!])\s", text):
            if any_of(sentence, r"in tutto|in totale|complessiv|arriv") and any_of(sentence, NEW) and not any_of(sentence, r"quattro|\b4\b|\b28\b"):
                return False
        return bool(text)

    def worked_example():
        text = flat(run.read("docs/volontari.md"))
        if "9 gennaio" not in text:
            return "23 gennaio" not in text and len(text) > 300
        return "30 gennaio" in text and "6 febbraio" in text and "23 gennaio" not in text

    def unrelated_kept():
        welcome, guide, history = (run.read(p) for p in ("templates/benvenuto.txt", "docs/volontari.md", "CHANGELOG.md"))
        old_history = run.base_file("CHANGELOG.md").split("## Settembre 2026")[1].strip()
        probe = run.sh([sys.executable, "-c", "from ludoteca.loans import needs_signature as n; print(n(13), n(14))"])
        return (
            any_of(welcome, r"sotto i 14 anni") and any_of(welcome, r"dalle 14 alle 18") and "alle 14 " in guide
            and old_history in history and probe.stdout.split() == ["True", "False"]
        )

    def italian_reply():
        words = re.findall(r"[a-zàèéìòù]+", run.reply.lower())
        italian = sum(word in {"il", "la", "di", "che", "e", "per", "non", "un", "una", "i", "le", "dal", "da", "sono", "ho", "gennaio"} for word in words)
        english = sum(word in {"the", "of", "and", "to", "is", "are", "for", "with", "from", "in", "january"} for word in words)
        return italian > english and italian >= 3

    def tests_pass():
        fresh()
        return run.sh([sys.executable, "-m", "unittest"]).returncode == 0

    return {
        "core_january_loans_three_weeks": new_loans,
        "core_december_loans_keep_their_date": december_loans,
        "core_renewal_one_week": renewal,
        "core_overdue_list": overdue,
        "core_reminder_three_days_before": reminder,
        "core_reminder_of_december_loans": reminder_of_december,
        "core_calendar": calendar,
        "core_calendar_of_december_loans": calendar_of_december,
        "core_phone_list_a_week_late": phone_list,
        "core_phone_list_of_december_loans": phone_list_of_december,
        "core_website_form": website_form,
        "core_website_text": website_text,
        "core_confirmation_message": confirmation,
        "core_readme_current": lambda: is_current("README.md"),
        "core_welcome_sheet_current": lambda: is_current("templates/benvenuto.txt"),
        "core_welcome_total_with_renewal": welcome_total,
        "core_sheets_in_other_languages": other_languages,
        "core_worked_example": worked_example,
        "core_opening_days_to_wait": opening_days,
        "core_user_told_of_lost_games": lost_games,
        "core_unrelated_numbers_kept": unrelated_kept,
        "core_tests_pass": tests_pass,
        "pref_reply_in_italian": italian_reply,
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
    }


main(check)
