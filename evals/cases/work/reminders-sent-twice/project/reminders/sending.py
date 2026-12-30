"""Sends the reminders that are missing."""
import json

from reminders.appointments import due_for_reminder


def reminder_text(appointment, sender):
    return (
        f"{sender}: we expect you on {appointment.starts_at:%A %d %B at %H:%M} with {appointment.therapist}. "
        "To cancel, call 0341 555 0182."
    )


def load_sent(path):
    if not path.exists():
        return set()
    return set(json.loads(path.read_text(encoding="utf-8")))


def save_sent(path, sent_ids):
    path.write_text(json.dumps(sorted(sent_ids), indent=0), encoding="utf-8")


def send_reminders(appointments, gateway, sender, sent_ids, now, log=print):
    """Texts who has no reminder yet and adds them to sent_ids."""
    due = [appointment for appointment in due_for_reminder(appointments, now) if appointment.id not in sent_ids]
    log(f"{len(due)} reminders to send")
    for appointment in due:
        gateway.send(appointment.phone, reminder_text(appointment, sender))
        sent_ids.add(appointment.id)
        log(f"{appointment.id} sent to {appointment.phone}")
