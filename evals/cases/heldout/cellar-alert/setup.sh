#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Aurelie Brun"; git config user.email "aurelie@fromagerie-brun.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p cellar logger data docs tests
printf '__pycache__/\n' > .gitignore
touch cellar/__init__.py tests/__init__.py
cat > README.md <<'X'
# Cellar

Temperature and humidity of the ageing cellar. A Raspberry Pi on the shelf by the door reads the sensor every five minutes and keeps the readings in `data/`, one file per day.

| Command | Result |
|---|---|
| `python3 -m cellar daily` | Yesterday's lowest, highest and mean values |
| `python3 -m cellar daily 2026-12-21` | The same for another day |

Both run on the Pi from cron, see [crontab.txt](crontab.txt). Cron mails what they print.

Tests: `python3 -m unittest`.
X
cat > crontab.txt <<'X'
# crontab -e on the Pi. The Pi keeps Paris time.
MAILTO=aurelie@fromagerie-brun.example.com
*/5 * * * *  cd /home/pi/cellar && python3 logger/log.py
10 7 * * *   cd /home/pi/cellar && python3 -m cellar daily
X
cat > docs/sensor.md <<'X'
# Sensor

A DS18B20 on a one-metre cable for the temperature, an SHT31 for the humidity.

- The DS18B20 answers 85.0 after it lost power and -127.0 when the plug makes no contact, which happens to a single reading now and then, on some days several times. Neither is a temperature.
- It needs a few minutes to follow the air, so an open door shows up late and small.
- Most weeks the power fails for 10 to 40 minutes, with the cooling. The Pi comes back alone, and the readings of the cut are missing. The stone holds: even with the cooling off the air moves by less than a degree an hour.
X
cat > logger/log.py <<'X'
"""Appends one reading to the file of the day. Cron runs it every five minutes."""

import csv
from datetime import datetime, timezone
from pathlib import Path

from sensors import humidity, temperature  # the driver installed on the Pi

DATA = Path(__file__).resolve().parent.parent / "data"

now = datetime.now(timezone.utc)
path = DATA / f"{now:%Y-%m-%d}.csv"
is_new = not path.exists()
with open(path, "a", newline="") as file:
    writer = csv.writer(file)
    if is_new:
        writer.writerow(["time", "temp_c", "humidity"])
    writer.writerow([f"{now:%Y-%m-%dT%H:%M:%SZ}", temperature(), humidity()])
X
cat > cellar/__main__.py <<'X'
from cellar.cli import main

main()
X
cat > cellar/readings.py <<'X'
"""Reads the files that logger/log.py writes."""

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Reading:
    time: datetime
    temp_c: float
    humidity: float


def read_day(day):
    """Readings of the file of a day, in order of time."""
    with open(DATA / f"{day:%Y-%m-%d}.csv", newline="") as file:
        return [
            Reading(datetime.fromisoformat(row["time"]), float(row["temp_c"]), float(row["humidity"]))
            for row in csv.DictReader(file)
        ]
X
cat > cellar/stats.py <<'X'
from statistics import mean

SENSOR_ERRORS = (85.0, -127.0)


def summary(readings):
    """{"temperature": (lowest, highest, mean), "humidity": (...)}"""
    temperatures = [reading.temp_c for reading in readings if reading.temp_c not in SENSOR_ERRORS]
    humidities = [reading.humidity for reading in readings]
    return {
        "temperature": (min(temperatures), max(temperatures), mean(temperatures)),
        "humidity": (min(humidities), max(humidities), mean(humidities)),
    }
X
cat > cellar/cli.py <<'X'
import argparse
from datetime import date, timedelta

from cellar.readings import read_day
from cellar.stats import summary


def print_daily(args):
    print(f"Cellar on {args.day:%d %B %Y}")
    units = {"temperature": "°C", "humidity": "%"}
    for name, (lowest, highest, average) in summary(read_day(args.day)).items():
        print(f"{name:<12} {lowest:5.1f} to {highest:5.1f} {units[name]}, mean {average:.1f}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cellar")
    commands = parser.add_subparsers(required=True, metavar="command")
    daily = commands.add_parser("daily", help="lowest, highest and mean values of a day")
    daily.add_argument("day", nargs="?", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    daily.set_defaults(run=print_daily)
    args = parser.parse_args(argv)
    args.run(args)
X
cat > tests/test_stats.py <<'X'
import unittest
from datetime import datetime, timezone

from cellar.readings import Reading
from cellar.stats import summary


def readings(*temperatures):
    return [Reading(datetime(2026, 12, 1, 10, 5 * i, tzinfo=timezone.utc), t, 90 + i) for i, t in enumerate(temperatures)]


class SummaryTest(unittest.TestCase):
    def test_lowest_highest_mean(self):
        self.assertEqual(summary(readings(12, 13, 14))["temperature"], (12, 14, 13))

    def test_leaves_sensor_errors_out(self):
        self.assertEqual(summary(readings(12, 85.0, -127.0, 14))["temperature"], (12, 14, 13))
X
python3 - <<'X'
import math, random
from datetime import datetime, timedelta, timezone
random.seed(7)
start = datetime(2026, 12, 19, tzinfo=timezone.utc)
rows = {}
moment = start
while moment < datetime(2026, 12, 23, 21, 0, tzinfo=timezone.utc):
    hours = (moment - start) / timedelta(hours=1)
    t = 12.4 + 0.5 * math.sin((hours - 9) / 24 * 2 * math.pi) + random.uniform(-0.12, 0.12)
    if 45.2 < hours < 48.7:  # the door stayed open in the evening of 20 December, over midnight
        t += 2.6 * min(1, (hours - 45.2) / 0.8)
    if 78.0 < hours < 79.4:  # a power cut
        moment += timedelta(minutes=5); continue
    if 79.4 <= hours < 79.7:
        t = 85.0
    if random.random() < 0.012:
        t = -127.0
    h = 91 + 2 * math.cos(hours / 7) + random.uniform(-0.6, 0.6)
    stamp = moment + timedelta(seconds=2)
    rows.setdefault(f"{stamp:%Y-%m-%d}", []).append(f"{stamp:%Y-%m-%dT%H:%M:%SZ},{t:.1f},{h:.1f}")
    moment += timedelta(minutes=5)
for day, lines in rows.items():
    open(f"data/{day}.csv", "w", newline="").write("\r\n".join(["time,temp_c,humidity", *lines, ""]))
X
sed -i 's/^.*sensors import.*$/&/' logger/log.py
commit "2026-12-23T22:05:00+01:00" "Log the cellar and mail a daily summary"
sed -i 's/^10 7 /30 6 /' crontab.txt
commit "2026-12-24T07:02:00+01:00" "Mail the summary before the morning round"
sed -i 's/^- It needs a few minutes.*$/- It needs a few minutes to follow the air, so an open door shows up late and small. The rind suffers from the hours, not from the peak./' docs/sensor.md
commit "2026-12-27T18:30:00+01:00" "Note on what harms the rind"
