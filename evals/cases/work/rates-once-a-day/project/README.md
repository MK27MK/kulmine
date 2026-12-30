# offers

Compares the offers of our coffee suppliers in one currency.

```
python -m offers compare requests/green-coffee-2026-12.csv
python -m offers compare requests/green-coffee-2026-12.csv --in USD
python -m offers compare requests/green-coffee-2026-09.csv --on 2026-09-15
python -m offers rate GBP EUR
```

`--in` is the currency of the table (EUR by default), `--on` uses the rates of a past day, for the offers we have already accepted.

Rates come from the API in `config.ini`. It publishes on working days around 16:00: at the weekend `latest` is still Friday's.

Tests: `python -m unittest`
