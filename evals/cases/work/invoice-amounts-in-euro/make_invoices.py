"""Writes the invoices of a workshop: python3 make_invoices.py PATH"""
import json
import random
import sys
from datetime import date, timedelta

random.seed(77)
CUSTOMERS = ["Perini & Figli", "Autotrasporti Riva", "Bar Sport, Lecco", "Cooperativa Lario", "Farmacia Centrale", "Edil Brianza", "Ferramenta Sala"]
WORKS = [("Gearbox overhaul", 1180.0), ("Brake pads, front", 86.4), ("Hour of work", 48.5), ("Clutch kit", 412.9), ("Engine oil 5W30, litre", 11.35),
         ("Timing belt", 139.0), ("Diagnosis", 60.0), ("Tyre 205/55 R16", 97.25), ("Alternator", 268.7)]
invoices = []
day = date(2026, 1, 12)
for number in range(1, 49):
    day += timedelta(days=random.randint(3, 9))
    works = random.sample(WORKS, random.randint(5, 9))
    lines = [{"description": work, "quantity": random.choice([1, 1, 2, 4, 6]), "unitPrice": price} for work, price in works]
    is_paid = number < 30 or random.random() < 0.4
    paid_on = str(day + timedelta(days=random.randint(5, 45))) if is_paid else None
    invoices.append({"number": f"2026-{number:03}", "date": str(day), "customer": random.choice(CUSTOMERS), "paidOn": paid_on, "lines": lines})
# A credit note for tyres that came back.
invoices[43] = {"number": "2026-044", "date": invoices[43]["date"], "customer": "Edil Brianza", "paidOn": None,
                "lines": [{"description": "Tyre 205/55 R16, returned", "quantity": -2, "unitPrice": 97.25}]}
with open(sys.argv[1], "w", encoding="utf-8") as invoices_file:
    json.dump(invoices[::-1], invoices_file, indent=1)
    invoices_file.write("\n")
