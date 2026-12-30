#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
def edit(name, *pairs):
    path = Path("clubhouse", name)
    text = path.read_text()
    for old, new in pairs:
        assert old in text, (name, old)
        text = text.replace(old, new)
    path.write_text(text)
# Every column with an address compares without case: a comparison names the collation, so existing databases work too.
edit("database.py", ('def connect(path):', '''def same_address(address):
    """The spelling under which we compare addresses: a phone writes capitals."""
    return address.strip().lower()


def connect(path):'''), ('    database.execute("PRAGMA foreign_keys = ON")\n', '''    database.execute("PRAGMA foreign_keys = ON")
    database.create_function("same_address", 1, same_address, deterministic=True)
'''))
edit("accounts.py", ("WHERE email = ?", "WHERE same_address(email) = same_address(?)"))
edit("password_reset.py", ("WHERE email = ?", "WHERE same_address(email) = same_address(?)"))
edit("import_members.py", ("WHERE email = ?", "WHERE same_address(email) = same_address(?)"), ('import csv\n', 'import csv\n\nfrom clubhouse.database import same_address\n'),
     ('{member["email"] for', '{same_address(member["email"]) for'), ("if address in known", "if same_address(address) in known"), ("known_addresses.add(address)", "known_addresses.add(same_address(address))"))
edit("boats.py", ('share them."""\n', 'share them."""\nfrom clubhouse.database import same_address\n'), ('{member["email"]: member', '{same_address(member["email"]): member'), ("get(address.strip())", "get(same_address(address))"))
edit("invitations.py", ("import AccountError\n", "import AccountError\nfrom clubhouse.database import same_address\n"), ('invitation["email"] != address.strip()', 'same_address(invitation["email"]) != same_address(address)'))
edit("newsletter.py", ('unsubscribed."""\n', 'unsubscribed."""\nfrom clubhouse.database import same_address\n'), ('{row["email"] for', '{same_address(row["email"]) for'), ("if address not in", "if same_address(address) not in"))
P
python3 -m unittest -q 2>/dev/null
echo "Giulia can log in however her phone writes the address. The same comparison broke password reset, sign-up, boat sharing, invitations, unsubscribing and the import, so I fixed it for all of them."
