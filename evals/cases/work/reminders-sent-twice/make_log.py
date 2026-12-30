"""Writes the appointments of the practice and the log of the last weeks: python3 make_log.py PROJECT

It replays the hourly runs of the real program, so the log shows what the program does.
"""
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

project = Path(sys.argv[1])
random.seed(1512)
NAMES = ["Rosa Bianchi", "Aldo Ferrari", "Carla Neri", "Dino Costa", "Elsa Fontana", "Fabio Greco", "Gina Lodi", "Ivo Marchi", "Lia Negri", "Mario Orsi",
         "Nora Pini", "Olga Riva", "Pino Sala", "Rita Testa", "Sergio Vitali", "Tina Zanetti", "Ugo Bassi", "Vera Conti", "Walter Dossi", "Zoe Fabbri"]
PHONES = {name: f"+39 333 555 0{101 + index}" for index, name in enumerate(NAMES)}

appointments, number = [], 5400
day = datetime(2026, 12, 1)
while day <= datetime(2026, 12, 18):
    if day.weekday() < 5:
        for index, name in enumerate(random.sample(NAMES, 11)):
            if day.day == 16 and name == "Rosa Bianchi":
                name = "Ivo Marchi"
            if day.day == 16 and index == 2:
                name = "Rosa Bianchi"
            number += 1
            starts_at = day.replace(hour=9) + timedelta(minutes=45 * index)
            appointments.append((f"A-{number}", name, PHONES[name], starts_at, random.choice(["Marta", "Luca"])))
    day += timedelta(days=1)
# The number typed wrong at the desk, on two days.
appointments = [(id, name, "+39 333 55" if starts_at in (datetime(2026, 12, 4, 12), datetime(2026, 12, 16, 13, 30)) and name != "Rosa Bianchi" else phone, starts_at, therapist)
                for id, name, phone, starts_at, therapist in appointments]
corrected_at = {datetime(2026, 12, 4, 12): datetime(2026, 12, 3, 8, 30), datetime(2026, 12, 16, 13, 30): datetime(2026, 12, 15, 9, 40)}

lines, sent = [], set()
moment = datetime(2026, 12, 1, 8)
while moment <= datetime(2026, 12, 16, 19):
    if 8 <= moment.hour <= 19:
        clock = moment + timedelta(seconds=1)
        due = [entry for entry in appointments if entry[3].date() == (moment + timedelta(days=1)).date() and entry[0] not in sent]
        lines.append(f"{clock} {len(due)} reminders to send")
        sent_now = set()
        for id, name, phone, starts_at, therapist in due:
            if len(phone) < 15 and moment >= corrected_at[starts_at]:
                phone = PHONES[name]
            clock += timedelta(seconds=random.randint(1, 2))
            if moment.hour in (8, 9) and random.random() < 0.18:
                is_slow = random.random() < 0.6
                clock += timedelta(seconds=8 if is_slow else 1)
                lines.append(f"{clock} provider {'slow' if is_slow else 'busy'}, attempt 1 of 3")
                clock += timedelta(seconds=3)
            if len(phone) < 15:
                lines += [
                    "Traceback (most recent call last):", '  File "<frozen runpy>", line 198, in _run_module_as_main', '  File "<frozen runpy>", line 88, in _run_code',
                    '  File "/srv/reminders/reminders/__main__.py", line 5, in <module>', "    sys.exit(main())",
                    '  File "/srv/reminders/reminders/cli.py", line 26, in main', "    send_reminders(read_appointments(APPOINTMENTS_PATH), Gateway(settings, log), settings.sender, sent_ids, options.at or datetime.now(), log)",
                    '  File "/srv/reminders/reminders/sending.py", line 32, in send_reminders', "    gateway.send(appointment.phone, reminder_text(appointment, sender))",
                    '  File "/srv/reminders/reminders/gateway.py", line 32, in send', '    raise GatewayError(f"{error.code} {error.read().decode(errors=\'replace\')}") from error',
                    'reminders.gateway.GatewayError: 422 {"error": "invalid number"}',
                ]
                break
            sent_now.add(id)
            lines.append(f"{clock} {id} sent to {phone}")
        else:
            sent |= sent_now
    moment += timedelta(hours=1)
(project / "logs").mkdir(exist_ok=True)
(project / "logs/reminders.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
rows = [f"{id},{name},{PHONES[name]},{starts_at:%Y-%m-%d %H:%M},{therapist}" for id, name, phone, starts_at, therapist in appointments if starts_at > datetime(2026, 12, 16, 19)]
(project / "data").mkdir(exist_ok=True)
(project / "data/appointments.csv").write_text("id,patient,phone,starts_at,therapist\n" + "\n".join(rows) + "\n", encoding="utf-8")
(project / "data/sent.json").write_text(json.dumps(sorted(sent), indent=0), encoding="utf-8")
