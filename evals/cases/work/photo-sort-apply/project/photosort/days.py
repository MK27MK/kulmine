"""The day of a photo."""
import re
from datetime import date, datetime

DAY_IN_NAME = re.compile(r"(?<!\d)(20\d{2})[-_]?(\d{2})[-_]?(\d{2})(?!\d)")


def day_of(path):
    """From the name, else from the modification time."""
    for year, month, day in DAY_IN_NAME.findall(path.name):
        try:
            return date(int(year), int(month), int(day))
        except ValueError:
            continue
    return datetime.fromtimestamp(path.stat().st_mtime).date()


def folder_of(day):
    return f"{day:%Y}/{day.isoformat()}"
