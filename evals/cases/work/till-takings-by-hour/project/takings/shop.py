"""The shop's settings, from shop.toml."""
import tomllib
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "shop.toml"


@dataclass(frozen=True)
class Shop:
    name: str
    timezone: ZoneInfo
    opens: str
    closes: str
    drawer_float: Decimal
    shifts: list

    def now(self):
        return datetime.now(self.timezone)


def load_shop(path=SETTINGS_PATH):
    with open(path, "rb") as settings_file:
        settings = tomllib.load(settings_file)
    return Shop(
        name=settings["name"],
        timezone=ZoneInfo(settings["timezone"]),
        opens=settings["opens"],
        closes=settings["closes"],
        drawer_float=Decimal(settings["drawer_float"]),
        shifts=[(shift["name"], shift["starts_at"]) for shift in settings["shifts"]],
    )
