"""Settings of config.ini, with the secrets of the environment."""
import configparser
import os
from pathlib import Path

from refunds.kardo import KardoClient

ROOT = Path(__file__).resolve().parent.parent


def load_config():
    config = configparser.ConfigParser()
    config.read(ROOT / "config.ini", encoding="utf-8")
    return config


def kardo_client():
    kardo = load_config()["kardo"]
    return KardoClient(os.environ.get("KARDO_API_KEY", ""), kardo["url"], kardo.getfloat("timeout_seconds"))


def orders_path():
    return ROOT / load_config()["shop"]["orders"]
