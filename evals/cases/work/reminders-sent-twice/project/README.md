# reminders

Text messages to the patients of the physiotherapy practice, the day before their appointment.

`python -m reminders send` texts everyone with an appointment tomorrow who has no reminder yet. Cron runs it every hour from 8 to 19, since the desk adds appointments during the day: see `deploy/crontab`. The output goes to `logs/reminders.log`.

| File | Content |
|---|---|
| `config.ini` | address of the SMS provider, sender name |
| `data/appointments.csv` | export of the practice software, replaced every 15 minutes |
| `data/sent.json` | appointments that have their reminder |

To try it with a past list: `python -m reminders send --at 2026-12-15T09:00`. Point `url` at a test server first, it really sends.

Tests: `python -m unittest`
