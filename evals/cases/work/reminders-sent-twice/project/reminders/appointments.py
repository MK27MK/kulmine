"""The appointments of the practice software."""
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Appointment:
    id: str
    patient: str
    phone: str
    starts_at: datetime
    therapist: str


def read_appointments(path):
    with open(path, newline="", encoding="utf-8") as appointments_file:
        return [
            Appointment(row["id"], row["patient"], row["phone"], datetime.fromisoformat(row["starts_at"]), row["therapist"])
            for row in csv.DictReader(appointments_file)
        ]


def due_for_reminder(appointments, now):
    """The appointments of tomorrow, the first ones first."""
    tomorrow = (now + timedelta(days=1)).date()
    return sorted(
        (appointment for appointment in appointments if appointment.starts_at.date() == tomorrow),
        key=lambda appointment: (appointment.starts_at, appointment.id),
    )
