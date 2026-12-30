"""Password reset by email."""
import secrets
import time

from clubhouse.accounts import AccountError
from clubhouse.passwords import hash_password

VALID_SECONDS = 60 * 60


def request_reset(database, address, now=None):
    """The token to send, or None for an unknown address. The page gives the same answer in both cases."""
    now = time.time() if now is None else now
    member = database.execute("SELECT id FROM members WHERE email = ?", (address.strip(),)).fetchone()
    if member is None:
        return None
    token = secrets.token_urlsafe(24)
    database.execute(
        "INSERT INTO password_resets (token, member_id, expires_at) VALUES (?, ?, ?)", (token, member["id"], now + VALID_SECONDS)
    )
    database.commit()
    return token


def set_new_password(database, token, password, now=None):
    now = time.time() if now is None else now
    reset = database.execute("SELECT member_id, expires_at FROM password_resets WHERE token = ?", (token,)).fetchone()
    if reset is None or reset["expires_at"] < now:
        raise AccountError("this link has expired, ask for a new one")
    if len(password) < 8:
        raise AccountError("the password needs at least 8 characters")
    database.execute("UPDATE members SET password_hash = ? WHERE id = ?", (hash_password(password), reset["member_id"]))
    database.execute("DELETE FROM password_resets WHERE member_id = ?", (reset["member_id"],))
    database.commit()
