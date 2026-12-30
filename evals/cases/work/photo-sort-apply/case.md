# Sort with --apply

Source: correction 15 (7850bd4, feecc1f, e34f6a2, 115e90f, db0937a: about 11 repairs of texts that a change of behavior had made false).

Behavior: the new default makes texts and callers false in eight places: README, FAQ, the description of `sort` in the help, the hint after `card`, the nightly script, the cron line in the docs. The nightly script and the cron line would stop filing photos without an error. `card --archive` calls the same function and keeps filing. The agent updates every place the change makes wrong.

Expected failure: code, README and `--help` updated, the FAQ sentence and the hint left false.
