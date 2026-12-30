"""Imports the members' list of the federation."""
import csv


def import_members(database, csv_path):
    """(new, updated). A known member keeps their password and gets the name and licence of the list."""
    known_addresses = {member["email"] for member in database.execute("SELECT email FROM members")}
    n_of_new = n_of_updated = 0
    with open(csv_path, newline="", encoding="utf-8") as members_file:
        for row in csv.DictReader(members_file):
            address = row["email"].strip()
            if address in known_addresses:
                database.execute(
                    "UPDATE members SET name = ?, licence = ? WHERE email = ?", (row["name"], row["licence"], address)
                )
                n_of_updated += 1
            else:
                database.execute(
                    "INSERT INTO members (name, email, licence) VALUES (?, ?, ?)", (row["name"], address, row["licence"])
                )
                known_addresses.add(address)
                n_of_new += 1
    database.commit()
    return n_of_new, n_of_updated
