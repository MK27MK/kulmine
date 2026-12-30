# Exporting from the till

1. Close the day on the till (`Z` report).
2. Menu > Data > Export receipts > CSV, onto the USB stick.
3. Copy the file into `exports/` with the day as its name.

| Column | Content |
|---|---|
| `receipt` | Progressive number of the receipt |
| `closed_at` | Date and time the receipt was closed |
| `payment` | `cash` or `card` |
| `total` | Total in euro, with a dot |

A refund is a row of its own, with a negative total. The till keeps 30 days, so don't wait too long.

## Checking a day

`takings report` must agree with the `Z` report that the till printed that evening. Copy its two figures into `z-reports.csv`. When they differ from ours, the export is missing receipts: repeat it.
