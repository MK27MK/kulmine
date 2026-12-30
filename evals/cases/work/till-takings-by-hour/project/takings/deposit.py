"""The cash to bring to the bank, with the float left in the drawer."""
from decimal import Decimal

NOTES = [Decimal(value) for value in ("50", "20", "10", "5")]


def cash_to_deposit(receipts, drawer_float):
    cash = sum((receipt.total for receipt in receipts if receipt.payment == "cash"), Decimal(0))
    return max(cash - drawer_float, Decimal(0))


def suggested_notes(amount):
    """{note: how many}, from the largest; the rest stays in coins."""
    notes = {}
    for note in NOTES:
        n_of_notes, amount = divmod(amount, note)
        if n_of_notes:
            notes[note] = int(n_of_notes)
    return notes, amount
