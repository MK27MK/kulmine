"""Reads the CSV export of the till."""
import csv
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Receipt:
    number: int
    closed_at: datetime
    payment: str
    total: Decimal


def read_receipts(paths):
    receipts = []
    for path in paths:
        with open(path, newline="", encoding="utf-8") as export_file:
            for row in csv.DictReader(export_file):
                receipts.append(
                    Receipt(
                        number=int(row["receipt"]),
                        closed_at=datetime.fromisoformat(row["closed_at"]),
                        payment=row["payment"],
                        total=Decimal(row["total"]),
                    )
                )
    return receipts
