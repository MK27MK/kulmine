import unittest
from datetime import date, datetime
from decimal import Decimal

from takings.shifts import shift_of, takings_by_shift
from takings.till import Receipt

SHIFTS = [("morning", "06:30"), ("afternoon", "14:00")]


def receipt(number, moment, total):
    return Receipt(number, datetime.fromisoformat(moment), "cash", Decimal(total))


class ShiftsTest(unittest.TestCase):
    def test_shift_starts_on_the_minute(self):
        self.assertEqual(shift_of(datetime(2026, 11, 14, 13, 59), SHIFTS), "morning")
        self.assertEqual(shift_of(datetime(2026, 11, 14, 14, 0), SHIFTS), "afternoon")

    def test_adds_up_each_shift(self):
        receipts = [
            receipt(1, "2026-11-14 15:10:00", "4.00"),
            receipt(2, "2026-11-14 07:10:00", "2.50"),
            receipt(3, "2026-11-14 08:00:00", "1.50"),
        ]
        self.assertEqual(
            takings_by_shift(receipts, SHIFTS),
            [(date(2026, 11, 14), "morning", Decimal("4.00")), (date(2026, 11, 14), "afternoon", Decimal("4.00"))],
        )


if __name__ == "__main__":
    unittest.main()
