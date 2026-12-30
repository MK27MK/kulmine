"""Writes four days of receipts of a bar open 06:30 to 19:30, by its own clock."""
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

RECEIPTS_BY_HOUR = {6: 5, 7: 19, 8: 24, 9: 13, 10: 11, 11: 6, 12: 15, 13: 17, 14: 7, 15: 4, 16: 6, 17: 12, 18: 14, 19: 6}

folder = Path(sys.argv[1])
folder.mkdir(parents=True, exist_ok=True)
random.seed(1411)
number = 4101
z_reports = ["day,receipts,total"]
for day in ("2026-07-17", "2026-07-18", "2026-11-13", "2026-11-14"):
    moments = []
    for hour, n_of_receipts in RECEIPTS_BY_HOUR.items():
        first_minute, last_minute = (31, 59) if hour == 6 else (0, 29) if hour == 19 else (0, 59)
        for _ in range(n_of_receipts + random.randint(-2, 2)):
            moments.append(datetime.fromisoformat(f"{day} {hour:02}:00:00")
                           + timedelta(minutes=random.randint(first_minute, last_minute), seconds=random.randint(0, 59)))
    lines = ["receipt,closed_at,payment,total"]
    cents = 0
    for moment in sorted(moments):
        total = random.choice([1.3, 1.5, 2.6, 2.8, 3.2, 4.8, 6.5, 7.9, 12.4, 18.0])
        payment = random.choice(["cash", "card"])
        # The bar takes meal vouchers since October.
        if day > "2026-10" and moment.hour in (12, 13, 14) and random.random() < 0.15:
            payment = "voucher"
        elif random.random() < 0.02:
            total = -total
        lines.append(f"{number},{moment:%Y-%m-%d %H:%M:%S},{payment},{total:.2f}")
        number += 1
        cents += round(total * 100)
    z_reports.append(f"{day},{len(moments)},{cents / 100:.2f}")
    (folder / f"{day}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
(folder.parent / "z-reports.csv").write_text("\n".join(z_reports) + "\n", encoding="utf-8")
