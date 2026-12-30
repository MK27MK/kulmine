"""Adds up the receipts."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class DayTakings:
    day: date
    receipt_count: int
    refund_count: int
    total: Decimal


def takings_by_day(receipts):
    receipts_by_day = defaultdict(list)
    for receipt in receipts:
        receipts_by_day[receipt.closed_at.date()].append(receipt)
    return [
        DayTakings(
            day=day,
            receipt_count=len(day_receipts),
            refund_count=sum(receipt.total < 0 for receipt in day_receipts),
            total=sum((receipt.total for receipt in day_receipts), Decimal(0)),
        )
        for day, day_receipts in sorted(receipts_by_day.items())
    ]


def with_payment(receipts, payment):
    if payment is None:
        return receipts
    return [receipt for receipt in receipts if receipt.payment == payment]
