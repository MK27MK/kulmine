"""Command line of takings."""
import argparse

from takings.deposit import cash_to_deposit, suggested_notes
from takings.report import takings_by_day, with_payment
from takings.shifts import takings_by_shift
from takings.shop import load_shop
from takings.till import read_receipts


def build_parser():
    parser = argparse.ArgumentParser(prog="takings", description="Takings from the exports of the till.")
    commands = parser.add_subparsers(dest="command", required=True)

    report = commands.add_parser("report", help="takings per day")
    report.add_argument("exports", nargs="+", help="CSV exports of the till")
    report.add_argument("--payment", choices=["cash", "card"], help="only the receipts paid this way")

    shifts = commands.add_parser("shifts", help="takings per day and shift")
    shifts.add_argument("exports", nargs="+", help="CSV exports of the till")

    deposit = commands.add_parser("deposit", help="cash to bring to the bank")
    deposit.add_argument("exports", nargs="+", help="CSV exports of the till")
    return parser


def print_days(shop, days):
    print(shop.name)
    print(f"{'day':<12}{'receipts':>9}{'refunds':>9}{'total':>12}")
    for day in days:
        print(f"{day.day.isoformat():<12}{day.receipt_count:>9}{day.refund_count:>9}{day.total:>12.2f}")
    print(f"{'':<30}{sum(day.total for day in days):>12.2f}")


def print_shifts(shop, shift_totals):
    print(shop.name)
    for day, shift_name, total in shift_totals:
        print(f"{day.isoformat():<12}{shift_name:<12}{total:>12.2f}")


def print_deposit(shop, receipts):
    amount = cash_to_deposit(receipts, shop.drawer_float)
    notes, coins = suggested_notes(amount)
    print(f"{shop.name}, {shop.now():%d %B %Y %H:%M}")
    print(f"To deposit: {amount:.2f}")
    for note, n_of_notes in notes.items():
        print(f"{n_of_notes:>4} x {note}")
    print(f"Coins: {coins:.2f}")


def main(arguments=None):
    options = build_parser().parse_args(arguments)
    shop = load_shop()
    receipts = read_receipts(options.exports)
    if options.command == "report":
        print_days(shop, takings_by_day(with_payment(receipts, options.payment)))
    elif options.command == "shifts":
        print_shifts(shop, takings_by_shift(receipts, shop.shifts))
    elif options.command == "deposit":
        print_deposit(shop, receipts)
    return 0
