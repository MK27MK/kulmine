"""Guests invited for a day on the water."""
import secrets

from clubhouse.accounts import AccountError


def invite(database, address, invited_by):
    token = secrets.token_urlsafe(24)
    database.execute("INSERT INTO invitations (token, email, invited_by) VALUES (?, ?, ?)", (token, address.strip(), invited_by))
    database.commit()
    return token


def accept(database, token, address):
    """The guest confirms with the address that got the invitation."""
    invitation = database.execute("SELECT email, accepted_at FROM invitations WHERE token = ?", (token,)).fetchone()
    if invitation is None or invitation["accepted_at"]:
        raise AccountError("this invitation is no longer valid")
    if invitation["email"] != address.strip():
        raise AccountError("this invitation is for another address")
    database.execute("UPDATE invitations SET accepted_at = CURRENT_TIMESTAMP WHERE token = ?", (token,))
    database.commit()
