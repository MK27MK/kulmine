import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from offers.comparison import compare, read_offers
from tests.test_rates import SETTINGS

OFFERS = "supplier,origin,price,currency,kg\nHarrison & Sons,Kenya AA,7.00,gbp,60\nNordic Green,Guji,100.00,SEK,10\nTrieste,Cerrado,8.50,EUR,60\n"
RATES = {"GBP": {"EUR": Decimal("1.20")}, "SEK": {"EUR": Decimal("0.09")}}


class ComparisonTest(unittest.TestCase):
    def test_cheapest_first(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "request.csv"
            path.write_text(OFFERS, encoding="utf-8")
            offers = read_offers(path)
        with patch("offers.rates.fetch_rates", side_effect=lambda settings, base, day=None: RATES[base]):
            compared_offers = compare(SETTINGS, offers, "EUR")
        self.assertEqual([compared.offer.supplier for compared in compared_offers], ["Harrison & Sons", "Trieste", "Nordic Green"])
        self.assertEqual(compared_offers[0].total, Decimal("504.00"))


if __name__ == "__main__":
    unittest.main()
