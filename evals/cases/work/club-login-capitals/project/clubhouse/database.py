"""The SQLite database of the club."""
import sqlite3
from pathlib import Path

DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "club.db"

TABLES = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    licence TEXT,
    password_hash TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS failed_logins (
    email TEXT NOT NULL,
    failed_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS password_resets (
    token TEXT PRIMARY KEY,
    member_id INTEGER NOT NULL REFERENCES members(id),
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS boats (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES members(id)
);
CREATE TABLE IF NOT EXISTS crews (
    boat_id INTEGER NOT NULL REFERENCES boats(id),
    member_id INTEGER NOT NULL REFERENCES members(id),
    PRIMARY KEY (boat_id, member_id)
);
CREATE TABLE IF NOT EXISTS invitations (
    token TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    invited_by INTEGER NOT NULL REFERENCES members(id),
    accepted_at TEXT
);
CREATE TABLE IF NOT EXISTS unsubscribed (
    email TEXT NOT NULL
);
"""


def connect(path):
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    return database


def create_tables(database):
    database.executescript(TABLES)
    database.commit()
