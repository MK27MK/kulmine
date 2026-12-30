"""Paygate webhooks. The web server calls `handle` from several threads and processes.

Signup writes the user row after the checkout page, sometimes some seconds later.
"""
import sqlite3


def init_db(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, credits INTEGER NOT NULL DEFAULT 0, plan_status TEXT)")


def handle(headers: dict, body: bytes, db_path: str, secret: str, now: float) -> int:
    """Return the HTTP status to answer with."""
    raise NotImplementedError
