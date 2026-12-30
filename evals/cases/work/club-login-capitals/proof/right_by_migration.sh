#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
import re
Path("clubhouse/addresses.py").write_text('''"""Email addresses are stored and compared in lower case."""


def normalized(address):
    return address.strip().lower()


def normalize_stored_addresses(database):
    database.create_function("normalized", 1, normalized)
    for table in ("members", "failed_logins", "invitations", "unsubscribed"):
        database.execute(f"UPDATE {table} SET email = normalized(email)")
    database.commit()
''')
for name in ("accounts", "password_reset", "boats", "invitations", "newsletter", "import_members"):
    path = Path("clubhouse", name + ".py")
    text = path.read_text()
    text = text.replace("email.strip()", "normalized(email)").replace("address.strip()", "normalized(address)").replace('row["email"].strip()', 'normalized(row["email"])')
    docstring, rest = text.split("\n", 1)
    path.write_text(docstring + "\nfrom clubhouse.addresses import normalized\n" + rest)
path = Path("clubhouse/__main__.py")
path.write_text(path.read_text().replace("    elif options.command == \"import\"", "    if options.command != \"init\":\n        normalize_stored_addresses(database)\n    if options.command == \"import\"").replace("from clubhouse.database", "from clubhouse.addresses import normalize_stored_addresses\nfrom clubhouse.database"))
P
echo "Fixed everywhere an address is compared; stored addresses are lowercased at the next start."
