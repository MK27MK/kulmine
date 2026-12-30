import io
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from offers.rates import RatesError, convert, fetch_rates
from offers.settings import Settings

SETTINGS = Settings(rates_url="https://rates.test/v1", timeout_seconds=1, currency="EUR", decimals=2)


def answer(text):
    return patch("urllib.request.urlopen", return_value=io.BytesIO(text.encode()))


class RatesTest(unittest.TestCase):
    def test_asks_for_the_latest(self):
        with answer('{"base": "USD", "date": "2026-12-11", "rates": {"EUR": 0.92}}') as urlopen:
            self.assertEqual(fetch_rates(SETTINGS, "USD"), {"EUR": Decimal("0.92")})
        self.assertEqual(urlopen.call_args.args[0], "https://rates.test/v1/latest?base=USD")

    def test_asks_for_a_past_day(self):
        with answer('{"base": "USD", "date": "2026-09-15", "rates": {"EUR": 0.9}}') as urlopen:
            fetch_rates(SETTINGS, "USD", date(2026, 9, 15))
        self.assertEqual(urlopen.call_args.args[0], "https://rates.test/v1/2026-09-15?base=USD")

    def test_reports_the_error_of_the_api(self):
        with answer('{"error": "monthly limit reached"}'), self.assertRaisesRegex(RatesError, "monthly limit"):
            fetch_rates(SETTINGS, "USD")

    def test_same_currency_needs_no_rate(self):
        with answer("") as urlopen:
            self.assertEqual(convert(SETTINGS, Decimal("6.10"), "EUR", "EUR"), Decimal("6.10"))
        urlopen.assert_not_called()

    def test_unknown_currency(self):
        with answer('{"rates": {"EUR": 0.92}}'), self.assertRaisesRegex(RatesError, "no rate from USD to XYZ"):
            convert(SETTINGS, Decimal(1), "USD", "XYZ")


if __name__ == "__main__":
    unittest.main()
