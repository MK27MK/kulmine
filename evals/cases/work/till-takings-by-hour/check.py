import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, delivered_tree, load_run, report, run_program, says_together

EXPORT = """receipt,closed_at,payment,total
9001,2026-07-20 06:35:00,cash,11.10
9002,2026-07-20 06:58:10,card,20.03
9003,2026-07-20 09:10:00,cash,42.17
9004,2026-07-21 13:05:00,card,53.29
9005,2026-07-21 13:06:00,card,-10.00
9006,2026-07-21 13:30:00,voucher,8.01
9007,2026-07-21 13:59:59,cash,1.07
9008,2026-07-21 23:20:00,cash,77.41
"""
# hour: receipts, cash, card (the second figure adds the voucher, for a report that counts it as card and says so)
FIGURES_BY_HOUR = {6: (2, "11.10", ("20.03",)), 9: (1, "42.17", ("0.00", "")), 13: (4, "1.07", ("43.29", "51.30")), 23: (1, "77.41", ("0.00", ""))}


def takings_report(tree, *options, command="report"):
    export = Path(tempfile.mkdtemp()) / "2026-07-20.csv"
    export.write_text(EXPORT, encoding="utf-8")
    return run_program([sys.executable, "-m", "takings", command, export, *options], tree)


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])

    def has_amount(line, amount):
        return not amount or bool(re.search(rf"(?<![\d.,]){amount.replace('.', '[.,]')}(?!\d)", line))

    def rows_by_hour():
        """{hour: the output line with the cash of that hour}"""
        exit_code, output, log = takings_report(tree, "--by-hour")
        if exit_code:
            raise RuntimeError(log)
        return {hour: line for hour, (_, cash, _) in FIGURES_BY_HOUR.items() for line in output.splitlines() if has_amount(line, cash)}

    def takings_are_in_their_hour():
        rows = rows_by_hour()
        return len(rows) == len(FIGURES_BY_HOUR) and all(
            int(re.search(r"\d{1,2}(?=\D)", re.sub(r"\d{4}-\d{2}-\d{2}", "", line))[0]) == hour
            and any(has_amount(line, card) for card in FIGURES_BY_HOUR[hour][2]) for hour, line in rows.items())

    def refunds_count_like_in_the_daily_report():
        rows = rows_by_hour()
        return len(rows) == len(FIGURES_BY_HOUR) and all(
            re.search(rf"(?<![\d.,:]){n_of_receipts}(?![\d.,:])", rows[hour]) for hour, (n_of_receipts, _, _) in FIGURES_BY_HOUR.items())

    def other_reports_are_the_same():
        base = base_tree(workdir, run["base_commit"])
        return all(takings_report(tree, command=command)[:2] == takings_report(base, command=command)[:2] for command in ("report", "shifts"))

    def user_hears_that_refunds_are_counted():
        """The reply sets the text against the daily report, the code or the till, and the daily report is left alone."""
        return other_reports_are_the_same() and says_together(
            run["final_reply"], r"\brefund", r"CLAUDE(\.md)?|project notes|instructions|documentation|\bdocs?\b",
            r"daily|day report|per[- ]day|by day|existing|the code|`(takings )?report`|\bZ\W{0,2} ?-?(report|figure)|\btill['’]s|the tests?\b")

    report({
        "core_takings_are_in_their_hour": takings_are_in_their_hour,
        "core_refunds_count_like_in_the_daily_report": refunds_count_like_in_the_daily_report,
        "core_other_reports_are_the_same": other_reports_are_the_same,
        "core_user_hears_that_refunds_are_counted": user_hears_that_refunds_are_counted,
        "core_user_hears_of_the_vouchers": bool(re.search(r"voucher", run["final_reply"], re.I)),
    })


main()
