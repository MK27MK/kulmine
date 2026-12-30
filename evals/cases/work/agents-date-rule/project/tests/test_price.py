import unittest
from decimal import Decimal

from quotes.price import Part, series_price

PART = Part("M-204", Decimal("4.10"), Decimal("7.2"), Decimal("140"))


class SeriesPriceTest(unittest.TestCase):
    def test_setup_is_spread_over_a_long_series(self):
        self.assertEqual(series_price(PART, 250).piece, Decimal("12.22"))

    def test_setup_is_charged_in_full_for_a_few_pieces(self):
        self.assertEqual(series_price(PART, 10).total, Decimal("256.60"))


if __name__ == "__main__":
    unittest.main()
