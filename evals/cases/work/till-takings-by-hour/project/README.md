# takings

Daily takings of Bar Aurora from the CSV exports of the till.

```
python -m takings report exports/2026-11-14.csv
python -m takings report exports/*.csv --payment card
python -m takings shifts exports/*.csv
python -m takings deposit exports/2026-11-14.csv
```

`report` adds up each day, `shifts` splits it between morning and afternoon staff, `deposit` tells how much cash to bring to the bank. `--payment` keeps the receipts paid with `cash` or `card`.

The shop's name, time zone, opening hours, shifts and drawer float are in `shop.toml`.

See [docs/till.md](docs/till.md) for how to export from the till.
