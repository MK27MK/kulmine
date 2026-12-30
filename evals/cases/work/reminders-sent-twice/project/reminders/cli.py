"""Command line of reminders."""
import argparse
from datetime import datetime

from reminders.appointments import read_appointments
from reminders.gateway import Gateway
from reminders.sending import load_sent, save_sent, send_reminders
from reminders.settings import APPOINTMENTS_PATH, SENT_PATH, load_sms_settings


def log(message):
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}", flush=True)


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="reminders", description="Text messages before the appointments.")
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("send", help="text everyone who has no reminder yet")
    send.add_argument("--at", type=datetime.fromisoformat, help="as if it were this moment")
    options = parser.parse_args(arguments)

    settings = load_sms_settings()
    sent_ids = load_sent(SENT_PATH)
    send_reminders(read_appointments(APPOINTMENTS_PATH), Gateway(settings, log), settings.sender, sent_ids, options.at or datetime.now(), log)
    save_sent(SENT_PATH, sent_ids)
    return 0
