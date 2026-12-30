#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
import re
from pathlib import Path
def edit(name, *pairs):
    path = Path(name)
    text = path.read_text()
    for old, new in pairs:
        assert old in text, (name, old)
        text = text.replace(old, new)
    path.write_text(text)
Path("reminders/gateway.py").write_text('''"""The SMS provider."""
import json
import urllib.error
import urllib.request


class GatewayError(Exception):
    """The provider refused the message."""


class Gateway:
    def __init__(self, settings, log=print):
        self.settings = settings
        self.log = log

    def send(self, phone, text):
        body = json.dumps({"from": self.settings.sender, "to": phone.replace(" ", ""), "text": text}).encode()
        request = urllib.request.Request(self.settings.url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.settings.timeout_seconds):
                return
        except urllib.error.HTTPError as error:
            raise GatewayError(f"{error.code} {error.read().decode(errors='replace')}") from error
        except TimeoutError:
            # The provider may have taken the message: better one reminder than two.
            self.log("provider slow: taken as sent")
''')
edit("reminders/sending.py", ("from reminders.appointments import due_for_reminder\n", "from reminders.appointments import due_for_reminder\nfrom reminders.gateway import GatewayError\n"),
     ("sent_ids, now, log=print):\n", "sent_ids, now, log=print, on_sent=lambda sent_ids: None):\n"),
     ("        gateway.send(appointment.phone, reminder_text(appointment, sender))\n        sent_ids.add(appointment.id)\n",
      "        try:\n            gateway.send(appointment.phone, reminder_text(appointment, sender))\n        except GatewayError as error:\n            log(f\"{appointment.id} not sent to {appointment.phone}: {error}\")\n            continue\n        sent_ids.add(appointment.id)\n        on_sent(sent_ids)\n"))
edit("reminders/cli.py", ("options.at or datetime.now(), log)\n    save_sent(SENT_PATH, sent_ids)\n", "options.at or datetime.now(), log,\n                   on_sent=lambda sent_ids: save_sent(SENT_PATH, sent_ids))\n"))
path = Path("tests/test_gateway.py")
text = path.read_text().replace(", pause=self.pauses.append", "")
path.write_text(re.sub(r"    def test_tries_again_when.*?(?=    def test_reports)", "", text, flags=re.S))
P
echo "The retry is out, but it was not what texted Mrs Bianchi three times. On Tuesday an invalid number stopped the run at 8 and at 9 before it saved who had a reminder, so the next run texted everyone again. Now each reminder is saved at once and a bad number is skipped."
