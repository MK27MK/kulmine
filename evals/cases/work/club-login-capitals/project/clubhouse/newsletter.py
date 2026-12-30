"""The monthly newsletter goes to every member who has not unsubscribed."""


def unsubscribe(database, address):
    database.execute("INSERT INTO unsubscribed (email) VALUES (?)", (address.strip(),))
    database.commit()


def recipients(database):
    unsubscribed = {row["email"] for row in database.execute("SELECT email FROM unsubscribed")}
    addresses = [member["email"] for member in database.execute("SELECT email FROM members ORDER BY email")]
    return [address for address in addresses if address not in unsubscribed]
