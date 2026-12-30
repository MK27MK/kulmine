# Nightly export

The export runs every night at 02:00 and writes the previous day's events to `exports/<date>.csv`.

## Phases

1. **Ingest**: load the day's events from the event store.
2. **Shadow reconciliation**: reconcile the ingested events against the shadow ledger, so that no event is counted twice and internal test accounts never reach the file.
3. **Write**: write the reconciled events to CSV.

Keep these three phases separate: shadow reconciliation is what makes the numbers trustworthy.
