"""SQLite access. One connection per call, WAL mode, explicit transactions."""
import os
import sqlite3

DB_PATH = os.environ.get("TICKET_DB", "tickets.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0)
);
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events(id),
    email TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    status TEXT NOT NULL CHECK (status IN ('held','confirmed','cancelled')),
    expires_at REAL,           -- unix time; only meaningful while held
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_res_event ON reservations(event_id, status);
"""


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init(path: str | None = None) -> None:
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.close()
