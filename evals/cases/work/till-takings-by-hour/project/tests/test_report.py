import unittest
from datetime import date, datetime
from decimal import Decimal

from takings.report import takings_by_day, with_payment
from takings.till import Receipt


def receipt(number, day, hour, total, payment="cash"):
    return Receipt(number, datetime(2026, 11, day, hour, 15), payment, Decimal(total))


class TakingsByDayTest(unittest.TestCase):
    def test_adds_up_each_day(self):
        days = takings_by_day([receipt(1, 14, 7, "2.50"), receipt(2, 15, 8, "3.00"), receipt(3, 14, 19, "10.00")])
        self.assertEqual([day.day for day in days], [date(2026, 11, 14), date(2026, 11, 15)])
        self.assertEqual([day.total for day in days], [Decimal("12.50"), Decimal("3.00")])

    def test_counts_refunds(self):
        day, = takings_by_day([receipt(1, 14, 7, "2.50"), receipt(2, 14, 8, "-2.50")])
        self.assertEqual((day.receipt_count, day.refund_count, day.total), (2, 1, Decimal("0.00")))

    def test_filters_by_payment(self):
        receipts = [receipt(1, 14, 7, "2.50"), receipt(2, 14, 8, "3.00", payment="card")]
        self.assertEqual([kept.number for kept in with_payment(receipts, "card")], [2])


if __name__ == "__main__":
    unittest.main()
