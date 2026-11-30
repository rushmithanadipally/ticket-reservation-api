"""Business logic. Overselling is prevented by doing the availability check and
the insert inside one BEGIN IMMEDIATE transaction, which takes SQLite's write
lock up front so two concurrent requests cannot both see the last seat free."""
import sqlite3
import time

HOLD_SECONDS = 300


class NotFound(Exception):
    pass


class SoldOut(Exception):
    pass


class BadState(Exception):
    pass


def _taken(conn: sqlite3.Connection, event_id: int, now: float) -> int:
    row = conn.execute(
        """SELECT COALESCE(SUM(quantity), 0) FROM reservations
           WHERE event_id = ? AND (status = 'confirmed'
                 OR (status = 'held' AND expires_at > ?))""",
        (event_id, now),
    ).fetchone()
    return row[0]


def availability(conn, event_id: int, now: float | None = None) -> dict:
    now = now or time.time()
    ev = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not ev:
        raise NotFound("event not found")
    taken = _taken(conn, event_id, now)
    return {**dict(ev), "available": ev["capacity"] - taken}


def reserve(conn, event_id: int, email: str, quantity: int, now: float | None = None) -> dict:
    now = now or time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        ev = conn.execute("SELECT capacity FROM events WHERE id = ?", (event_id,)).fetchone()
        if not ev:
            raise NotFound("event not found")
        if ev["capacity"] - _taken(conn, event_id, now) < quantity:
            raise SoldOut("not enough tickets left")
        cur = conn.execute(
            """INSERT INTO reservations (event_id, email, quantity, status, expires_at, created_at)
               VALUES (?, ?, ?, 'held', ?, ?)""",
            (event_id, email, quantity, now + HOLD_SECONDS, now),
        )
        conn.execute("COMMIT")
        return get_reservation(conn, cur.lastrowid)
    except Exception:
        conn.execute("ROLLBACK")
        raise


def get_reservation(conn, res_id: int) -> dict:
    row = conn.execute("SELECT * FROM reservations WHERE id = ?", (res_id,)).fetchone()
    if not row:
        raise NotFound("reservation not found")
    return dict(row)


def confirm(conn, res_id: int, now: float | None = None) -> dict:
    now = now or time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = get_reservation(conn, res_id)
        if r["status"] != "held":
            raise BadState(f"reservation is {r['status']}")
        if r["expires_at"] <= now:
            raise BadState("hold expired")
        conn.execute("UPDATE reservations SET status='confirmed', expires_at=NULL WHERE id=?", (res_id,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return get_reservation(conn, res_id)


def cancel(conn, res_id: int) -> dict:
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = get_reservation(conn, res_id)
        if r["status"] == "cancelled":
            raise BadState("already cancelled")
        conn.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (res_id,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return get_reservation(conn, res_id)
