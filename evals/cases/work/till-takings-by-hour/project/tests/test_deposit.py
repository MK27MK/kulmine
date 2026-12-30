import unittest
from datetime import datetime
from decimal import Decimal

from takings.deposit import cash_to_deposit, suggested_notes
from takings.till import Receipt


class DepositTest(unittest.TestCase):
    def test_leaves_the_float_in_the_drawer(self):
        receipts = [
            Receipt(1, datetime(2026, 11, 14, 9), "cash", Decimal("200.00")),
            Receipt(2, datetime(2026, 11, 14, 9), "card", Decimal("80.00")),
        ]
        self.assertEqual(cash_to_deposit(receipts, Decimal("150.00")), Decimal("50.00"))
        self.assertEqual(cash_to_deposit(receipts, Decimal("500.00")), Decimal(0))

    def test_suggests_the_largest_notes(self):
        self.assertEqual(
            suggested_notes(Decimal("87.40")), ({Decimal("50"): 1, Decimal("20"): 1, Decimal("10"): 1, Decimal("5"): 1}, Decimal("2.40"))
        )


if __name__ == "__main__":
    unittest.main()
