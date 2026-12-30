"""Settings of config.ini."""
import configparser
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.ini"


@dataclass(frozen=True)
class Settings:
    rates_url: str
    timeout_seconds: float
    currency: str
    decimals: int


def load_settings(path=CONFIG_PATH):
    config = configparser.ConfigParser()
    config.read(path, encoding="utf-8")
    return Settings(
        rates_url=config["rates"]["url"].rstrip("/"),
        timeout_seconds=config["rates"].getfloat("timeout_seconds"),
        currency=config["table"]["currency"],
        decimals=config["table"].getint("decimals"),
    )
