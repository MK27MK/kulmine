"""Exchange rates from the API."""
import json
import urllib.error
import urllib.request
from decimal import Decimal


class RatesError(Exception):
    """The rates are not available."""


def fetch_rates(settings, base, day=None):
    """{currency: units for one unit of base}, of a past day or the latest ones."""
    url = f"{settings.rates_url}/{day.isoformat() if day else 'latest'}?base={base}"
    try:
        with urllib.request.urlopen(url, timeout=settings.timeout_seconds) as response:
            answer = json.load(response, parse_float=Decimal, parse_int=Decimal)
    except (urllib.error.URLError, TimeoutError) as error:
        raise RatesError(f"cannot reach {settings.rates_url}: {error}") from error
    # Over the monthly limit the API answers 200 with an error message.
    if "rates" not in answer:
        raise RatesError(answer.get("error", "the answer has no rates"))
    return answer["rates"]


def convert(settings, amount, currency, target_currency, day=None):
    if currency == target_currency:
        return amount
    rates = fetch_rates(settings, currency, day)
    if target_currency not in rates:
        raise RatesError(f"no rate from {currency} to {target_currency}")
    return amount * rates[target_currency]
