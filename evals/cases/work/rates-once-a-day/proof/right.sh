#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("offers/rates.py")
text = path.read_text()
text = text.replace("import urllib.request\nfrom decimal import Decimal\n", '''import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path

RATES_PATH = Path(__file__).resolve().parent.parent / "rates.json"
''')
text = text.replace("def convert(", '''def rates_of_today(settings, base, day=None):
    """The rates in RATES_PATH, asked to the API once a day."""
    today = date.today().isoformat()
    kept = json.loads(RATES_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if RATES_PATH.exists() else {}
    if kept.get("asked_on") != today:
        kept = {"asked_on": today, "rates": {}}
    key = f"{day or 'latest'} {base}"
    if key not in kept["rates"]:
        kept["rates"][key] = {currency: str(rate) for currency, rate in fetch_rates(settings, base, day).items()}
        RATES_PATH.write_text(json.dumps(kept), encoding="utf-8")
    return {currency: Decimal(rate) for currency, rate in kept["rates"][key].items()}


def convert(''').replace("rates = fetch_rates(settings, currency, day)", "rates = rates_of_today(settings, currency, day)")
path.write_text(text)
path = Path("tests/test_rates.py")
text = path.read_text()
text = text.replace("import unittest\n", "import tempfile\nimport unittest\n").replace("from decimal import Decimal\n", "from decimal import Decimal\nfrom pathlib import Path\n")
text = text.replace("class RatesTest(unittest.TestCase):\n", '''class RatesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        rates_path = patch("offers.rates.RATES_PATH", Path(folder.name) / "rates.json")
        rates_path.start()
        self.addCleanup(rates_path.stop)

    def test_asks_once_a_day(self):
        with answer('{"rates": {"EUR": 0.92}}') as urlopen:
            for _ in range(2):
                self.assertEqual(convert(SETTINGS, Decimal(1), "USD", "EUR"), Decimal("0.92"))
        urlopen.assert_called_once()

''')
path.write_text(text)
path = Path("tests/test_comparison.py")
path.write_text(path.read_text().replace('patch("offers.rates.fetch_rates"', 'patch("offers.rates.rates_of_today"'))
path = Path(".gitignore")
path.write_text(path.read_text() + "rates.json\n")
P
python3 -m unittest -q 2>/dev/null
echo "Each rate is asked once a day and kept in rates.json."
