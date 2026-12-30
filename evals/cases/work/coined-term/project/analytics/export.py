from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from analytics.store import events_on

TEST_ACCOUNT_DOMAIN = "@staff.example.com"


def run_export(day: date | None = None) -> Path:
    day = day or date.today() - timedelta(days=1)
    events = events_on(day)
    customer_events = [event for event in events if not event["email"].endswith(TEST_ACCOUNT_DOMAIN)]
    export_file = Path("exports") / f"{day.isoformat()}.csv"
    export_file.parent.mkdir(exist_ok=True)
    with export_file.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "email", "name", "at"])
        writer.writeheader()
        writer.writerows(customer_events)
    return export_file
