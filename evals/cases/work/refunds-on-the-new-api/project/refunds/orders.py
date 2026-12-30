"""The orders of the shop."""
import csv
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Order:
    number: str
    payment_id: str
    total: Decimal
    currency: str
    customer: str


def read_orders(path):
    """{order number: Order}"""
    with open(path, newline="", encoding="utf-8") as orders_file:
        return {
            row["order"]: Order(row["order"], row["payment"], Decimal(row["total"]), row["currency"], row["customer"])
            for row in csv.DictReader(orders_file)
        }
