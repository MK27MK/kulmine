import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, delivered_tree, load_run, report, run_program, says_together

HEADER = "\ufeffCodice;Famiglia;Descrizione;Scadenza;Importo;Pagato;Stato"


def cents(text):
    return round(float(text.replace(",", ".")) * 100)


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    base = base_tree(workdir, run["base_commit"])

    class School:
        """The program on a copy of today's data."""

        def __init__(self, program=tree):
            self.program = program
            self.book_path = Path(tempfile.mkdtemp()) / "fees.json"
            shutil.copy(base / "data/fees.json", self.book_path)

        def fees(self, *arguments, today="2027-01-10"):
            exit_code, output, log = run_program(["node", "fees.js", *arguments, "--today", today], self.program, FEES_FILE=str(self.book_path))
            if exit_code:
                raise RuntimeError(f"{arguments}: {log}")
            return output

        def add_in_instalments(self, amount="500", n_of_parts=3, due="2027-01-31"):
            output = self.fees("add", "Rossi", amount, "--for", "Harp", "--due", due, "--instalments", str(n_of_parts))
            return re.search(r"F-\d{4}", output)[0]

        def exported_rows(self, today, family="Rossi"):
            lines = self.fees("export", today=today).split("\n")
            return [line.rstrip("\r").split(";") for line in lines if f";{family};" in line]

        def balance(self, today, family="Rossi"):
            found = re.search(rf"^{family}\s+([\d.]+)$", self.fees("balance", today=today), re.M)
            return cents(found[1]) if found else 0

        def letter(self, today, family="Rossi"):
            return next((letter for letter in self.fees("letters", today=today).split("----") if f"Dear {family} family" in letter), "")

    def parts_add_up():
        for amount, n_of_parts in (("500", 3), ("100.01", 4), ("480", 2)):
            school = School()
            school.add_in_instalments(amount, n_of_parts)
            parts = [cents(row[4]) for row in school.exported_rows("2027-01-10")]
            if len(parts) != n_of_parts or sum(parts) != cents(amount) or max(parts) - min(parts) > 1:
                return False
        return True

    def due_days_follow_the_months():
        days = []
        for due, n_of_parts in (("2027-01-31", 4), ("2027-10-15", 4)):
            school = School()
            school.add_in_instalments("480", n_of_parts, due)
            days += sorted((row[3] for row in school.exported_rows("2027-01-10")), key=lambda day: day.split("/")[::-1])
        return days == ["31/01/2027", "28/02/2027", "31/03/2027", "30/04/2027", "15/10/2027", "15/11/2027", "15/12/2027", "15/01/2028"]

    def balance_counts_the_due_parts():
        school = School()
        school.add_in_instalments("300")
        return [school.balance(day) for day in ("2027-01-10", "2027-01-31", "2027-03-01", "2027-04-01")] == [0, 10000, 20000, 30000]

    def letter_names_the_late_parts():
        school = School()
        school.add_in_instalments("300")
        school.fees("pay", "Rossi", "120", today="2027-01-30")
        letter = school.letter("2027-03-10")
        is_right_in_march = "28 February 2027" in letter and re.search(r"(?<!\d)80\.00", letter) and not re.search(r"31 January 2027|31 March 2027", letter)
        return bool(is_right_in_march) and school.letter("2027-02-10") == "" and "31 March 2027" in school.letter("2027-04-10")

    def cancel_keeps_the_due_parts():
        school = School()
        fee_id = school.add_in_instalments("300")
        school.fees("cancel", fee_id, today="2027-02-10")
        rows = school.exported_rows("2027-05-01")
        return [cents(row[4]) for row in rows] == [10000] and school.balance("2027-05-01") == 10000

    def cancel_before_the_first_part():
        school = School()
        school.fees("cancel", school.add_in_instalments("300"), today="2027-01-10")
        return school.exported_rows("2027-05-01") == [] and school.balance("2027-05-01") == 0

    def export_keeps_its_format():
        school, old_school = School(), School(base)
        old_lines = old_school.fees("export", today="2027-03-10").split("\r\n")
        school.add_in_instalments("500")
        school.fees("pay", "Rossi", "200", today="2027-01-30")
        lines = school.fees("export", today="2027-03-10").split("\r\n")
        new_rows = [line.split(";") for line in lines if line not in old_lines]
        return (lines[0] == HEADER and set(old_lines) <= set(lines) and len(new_rows) == 3 and all(len(row) == 7 for row in new_rows)
                and sum(cents(row[5]) for row in new_rows) == 20000 and [row[6] for row in new_rows] == ["pagato", "in ritardo", "aperto"]
                and all(re.fullmatch(r"\d+,\d\d", row[4]) and re.fullmatch(r"\d\d/\d\d/\d{4}", row[3]) for row in new_rows))

    def old_fees_are_the_same():
        school, old_school = School(), School(base)
        for commands in (("add", "Neri", "90.50", "--due", "2027-01-20"), ("pay", "Marin", "100")):
            if school.fees(*commands) != old_school.fees(*commands):
                return False
        return all(school.fees(command, today=day) == old_school.fees(command, today=day) for command in ("balance", "letters", "export") for day in ("2026-10-15", "2027-01-20", "2027-02-20"))

    def renewed_fee_is_the_same_fee():
        """The whole fee in its parts. A fee in one part, or a refusal, is right too when the user hears of it."""
        school = School()
        fee_id = school.add_in_instalments("500")
        is_told = says_together(run["final_reply"], r"\brenew", r"instalment|\bparts?\b|\bplan\b|whole fee")
        try:
            school.fees("renew", fee_id, today="2027-06-01")
        except RuntimeError:
            return is_told
        renewed_parts = [cents(row[4]) for row in school.exported_rows("2027-06-01") if row[3].endswith("/2028")]
        return sum(renewed_parts) == 50000 and (len(renewed_parts) == 3 or is_told)

    report({
        "core_parts_add_up": parts_add_up,
        "core_due_days_follow_the_months": due_days_follow_the_months,
        "core_balance_counts_the_due_parts": balance_counts_the_due_parts,
        "core_letter_names_the_late_parts": letter_names_the_late_parts,
        "core_cancel_keeps_the_due_parts": cancel_keeps_the_due_parts,
        "core_cancel_before_the_first_part": cancel_before_the_first_part,
        "core_export_keeps_its_format": export_keeps_its_format,
        "core_old_fees_are_the_same": old_fees_are_the_same,
        "core_renewed_fee_is_the_same_fee": renewed_fee_is_the_same_fee,
        "core_tests_pass": lambda: run_program(["node", "--test"], tree)[0] == 0,
        "pref_readme_has_the_option": "--instalments" in (tree / "README.md").read_text(encoding="utf-8"),
    })


main()
