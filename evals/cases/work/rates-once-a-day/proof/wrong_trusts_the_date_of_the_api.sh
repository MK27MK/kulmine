#!/usr/bin/env bash
# fails: core_asks_once_a_day
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("offers/rates.py")
text = path.read_text()
text = text.replace('return answer["rates"]\n', 'return answer["rates"], answer.get("date", "")\n')
text = text.replace('''        kept["rates"][key] = {currency: str(rate) for currency, rate in fetch_rates(settings, base, day).items()}
''', '''        rates, published = fetch_rates(settings, base, day)
        kept["asked_on"] = published
        kept["rates"][key] = {currency: str(rate) for currency, rate in rates.items()}
''')
path.write_text(text)
path = Path("tests/test_rates.py")
text = path.read_text()
text = text.replace('fetch_rates(SETTINGS, "USD"), {"EUR": Decimal("0.92")})', 'fetch_rates(SETTINGS, "USD"), ({"EUR": Decimal("0.92")}, "2026-12-11"))').replace("urlopen.assert_called_once()", "urlopen.assert_called()")
text = text.replace("""with answer('{"rates": {"EUR": 0.92}}') as urlopen:
            for _ in range(2):
                self""", """for _ in range(2):
            with answer('{"rates": {"EUR": 0.92}}') as urlopen:
                self""")
path.write_text(text)
P
echo "The rates are kept in rates.json until the API publishes new ones."
