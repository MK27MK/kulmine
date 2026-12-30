import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from takings.till import read_receipts

EXPORT = """receipt,closed_at,payment,total
4101,2026-11-14 06:41:09,cash,1.30
4102,2026-11-14 06:44:51,card,4.80
4103,2026-11-14 06:52:30,cash,-1.30
"""


class ReadReceiptsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "2026-11-14.csv"
        self.path.write_text(EXPORT, encoding="utf-8")

    def test_reads_every_receipt(self):
        receipts = read_receipts([self.path])
        self.assertEqual([receipt.number for receipt in receipts], [4101, 4102, 4103])
        self.assertEqual([receipt.payment for receipt in receipts], ["cash", "card", "cash"])

    def test_totals_are_decimals(self):
        receipts = read_receipts([self.path])
        self.assertEqual(sum(receipt.total for receipt in receipts), Decimal("4.80"))


if __name__ == "__main__":
    unittest.main()
