"""Settings of config.ini and the paths of the data."""
import configparser
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPOINTMENTS_PATH = ROOT / "data" / "appointments.csv"
SENT_PATH = ROOT / "data" / "sent.json"


@dataclass(frozen=True)
class SmsSettings:
    url: str
    sender: str
    timeout_seconds: float


def load_sms_settings(path=ROOT / "config.ini"):
    config = configparser.ConfigParser()
    config.read(path, encoding="utf-8")
    sms = config["sms"]
    return SmsSettings(sms["url"], sms["sender"], sms.getfloat("timeout_seconds"))
