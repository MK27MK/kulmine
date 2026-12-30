import unittest
from datetime import datetime

from reminders.appointments import Appointment
from reminders.sending import reminder_text, send_reminders

NOW = datetime(2026, 12, 14, 9)


class FakeGateway:
    def __init__(self):
        self.phones = []

    def send(self, phone, text):
        self.phones.append(phone)


def appointment(number, starts_at):
    return Appointment(f"A-{number}", "Rosa Bianchi", f"+39 333 555 {number}", datetime.fromisoformat(starts_at), "Marta")


class SendingTest(unittest.TestCase):
    def test_texts_tomorrow(self):
        gateway = FakeGateway()
        appointments = [appointment(1, "2026-12-15 08:30"), appointment(2, "2026-12-16 09:30"), appointment(3, "2026-12-14 15:00")]
        send_reminders(appointments, gateway, "FisioLario", set(), NOW, log=lambda message: None)
        self.assertEqual(gateway.phones, ["+39 333 555 1"])

    def test_skips_who_has_the_reminder(self):
        gateway, sent_ids = FakeGateway(), set()
        for _ in range(2):
            send_reminders([appointment(1, "2026-12-15 08:30")], gateway, "FisioLario", sent_ids, NOW, log=lambda message: None)
        self.assertEqual(len(gateway.phones), 1)
        self.assertEqual(sent_ids, {"A-1"})

    def test_text(self):
        self.assertIn("Tuesday 15 December at 08:30 with Marta", reminder_text(appointment(1, "2026-12-15 08:30"), "FisioLario"))


if __name__ == "__main__":
    unittest.main()
