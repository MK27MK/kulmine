"""Sign-up and log-in."""
import time

from clubhouse.passwords import hash_password, matches

MAX_FAILED_LOGINS = 5
LOCK_SECONDS = 15 * 60


class AccountError(Exception):
    """A message for the person at the form."""


def sign_up(database, name, email, password):
    email = email.strip()
    if "@" not in email:
        raise AccountError("this is not an email address")
    if len(password) < 8:
        raise AccountError("the password needs at least 8 characters")
    if database.execute("SELECT 1 FROM members WHERE email = ?", (email,)).fetchone():
        raise AccountError("this address already has an account")
    cursor = database.execute(
        "INSERT INTO members (name, email, password_hash) VALUES (?, ?, ?)", (name.strip(), email, hash_password(password))
    )
    database.commit()
    return cursor.lastrowid


def log_in(database, email, password, now=None):
    """The member's id."""
    now = time.time() if now is None else now
    email = email.strip()
    if is_locked(database, email, now):
        raise AccountError("too many attempts, try again in 15 minutes")
    member = database.execute("SELECT id, password_hash FROM members WHERE email = ?", (email,)).fetchone()
    if member is None or not matches(password, member["password_hash"]):
        database.execute("INSERT INTO failed_logins (email, failed_at) VALUES (?, ?)", (email, now))
        database.commit()
        raise AccountError("wrong email or password")
    database.execute("DELETE FROM failed_logins WHERE email = ?", (email,))
    database.commit()
    return member["id"]


def is_locked(database, email, now):
    n_of_failures = database.execute(
        "SELECT COUNT(*) FROM failed_logins WHERE email = ? AND failed_at > ?", (email, now - LOCK_SECONDS)
    ).fetchone()[0]
    return n_of_failures >= MAX_FAILED_LOGINS
