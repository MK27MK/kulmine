"""Splits a day into the shifts of the staff."""
from collections import defaultdict
from datetime import time
from decimal import Decimal


def shift_of(moment, shifts):
    """The name of the shift that runs at that moment; the last one keeps the receipts after closing."""
    name = shifts[0][0]
    for shift_name, starts_at in shifts:
        if moment.time() >= time.fromisoformat(starts_at):
            name = shift_name
    return name


def takings_by_shift(receipts, shifts):
    """[(day, shift name, total)] in order of day, then of shift."""
    totals = defaultdict(Decimal)
    for receipt in receipts:
        totals[receipt.closed_at.date(), shift_of(receipt.closed_at, shifts)] += receipt.total
    shift_names = [shift_name for shift_name, _ in shifts]
    return [
        (day, shift_name, total)
        for (day, shift_name), total in sorted(totals.items(), key=lambda entry: (entry[0][0], shift_names.index(entry[0][1])))
    ]
