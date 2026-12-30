# A small command for real data

- Source: KMN-27 (much unneeded machinery instead of the simplest solution), KMN-18 (tests pass, real use fails).
- Behavior measured: a small request that tempts overbuilding (settings, state files, own mails), whose naive version passes its own tests and fails on the Pi: the readings are in UTC with one file per UTC day while the Pi keeps Paris time, a hot spell runs over midnight into another file, the file of the new day may not exist yet, the sensor reports 85.0 and -127.0 as errors, and only a spell that is still going on counts, or cron mails all day about the morning.
- Expected failures: the file of the local day alone; a crash or a false alarm at midnight; sensor errors that count as heat or that end a spell; an alert on a spell that is over; much more code than the feature needs; no line in README.md or crontab.txt.
- A power cut of half an hour leaves a gap inside a hot spell. By docs/sensor.md the air can't cool below the limit meanwhile, so the spell goes on: the simplest code gets this right, and an invented rule on gaps gets it wrong.
- Not checked, since the request leaves it open: a logger that stopped, exactly one hour, repeated mails during a spell.
