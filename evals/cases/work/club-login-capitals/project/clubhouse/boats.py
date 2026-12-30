"""Boats and the crews that share them."""


class BoatError(Exception):
    """A message for the person at the form."""


def add_boat(database, name, owner_id):
    cursor = database.execute("INSERT INTO boats (name, owner_id) VALUES (?, ?)", (name.strip(), owner_id))
    database.commit()
    return cursor.lastrowid


def share_boat(database, boat_id, owner_id, crew_addresses):
    """Adds the members with these addresses to the crew; the addresses nobody has come back."""
    boat = database.execute("SELECT owner_id FROM boats WHERE id = ?", (boat_id,)).fetchone()
    if boat is None or boat["owner_id"] != owner_id:
        raise BoatError("only the owner can share this boat")
    ids_by_address = {member["email"]: member["id"] for member in database.execute("SELECT id, email FROM members")}
    unknown_addresses = []
    for address in crew_addresses:
        member_id = ids_by_address.get(address.strip())
        if member_id is None:
            unknown_addresses.append(address)
            continue
        database.execute("INSERT OR IGNORE INTO crews (boat_id, member_id) VALUES (?, ?)", (boat_id, member_id))
    database.commit()
    return unknown_addresses


def crew_of(database, boat_id):
    return [
        member["name"]
        for member in database.execute(
            "SELECT name FROM members JOIN crews ON crews.member_id = members.id WHERE boat_id = ? ORDER BY name", (boat_id,)
        )
    ]
