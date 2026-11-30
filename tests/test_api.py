import os
import threading
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    path = str(tmp_path / "t.db")
    monkeypatch.setenv("TICKET_DB", path)
    from app import db
    monkeypatch.setattr(db, "DB_PATH", path)
    from app.main import app
    with TestClient(app) as c:
        yield c


def make_event(c, capacity=5):
    r = c.post("/events", json={"name": "Show", "starts_at": "2027-01-01T20:00:00", "capacity": capacity})
    assert r.status_code == 201
    return r.json()["id"]


def test_reserve_and_confirm(client):
    eid = make_event(client)
    r = client.post(f"/events/{eid}/reservations", json={"email": "a@b.co", "quantity": 2})
    assert r.status_code == 201 and r.json()["status"] == "held"
    assert client.get(f"/events/{eid}").json()["available"] == 3
    rid = r.json()["id"]
    assert client.post(f"/reservations/{rid}/confirm").json()["status"] == "confirmed"


def test_sold_out(client):
    eid = make_event(client, 2)
    assert client.post(f"/events/{eid}/reservations", json={"email": "a@b.co", "quantity": 2}).status_code == 201
    assert client.post(f"/events/{eid}/reservations", json={"email": "c@d.co", "quantity": 1}).status_code == 409


def test_cancel_frees_tickets(client):
    eid = make_event(client, 1)
    rid = client.post(f"/events/{eid}/reservations", json={"email": "a@b.co", "quantity": 1}).json()["id"]
    client.post(f"/reservations/{rid}/cancel")
    assert client.get(f"/events/{eid}").json()["available"] == 1


def test_expired_hold_releases_and_cannot_confirm(client):
    from app import db, service
    eid = make_event(client, 1)
    conn = db.connect()
    r = service.reserve(conn, eid, "a@b.co", 1, now=time.time() - 1000)
    assert service.availability(conn, eid)["available"] == 1
    with pytest.raises(service.BadState):
        service.confirm(conn, r["id"])


def test_validation_and_404(client):
    assert client.post("/events", json={"name": "x", "starts_at": "t", "capacity": 0}).status_code == 422
    assert client.get("/events/999").status_code == 404
    eid = make_event(client)
    assert client.post(f"/events/{eid}/reservations", json={"email": "bad", "quantity": 1}).status_code == 422


def test_no_overselling_under_concurrency(tmp_path):
    from app import db, service
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.connect(path)
    conn.execute("INSERT INTO events (name, starts_at, capacity) VALUES ('x','t',10)")
    ok, lock = [], threading.Lock()

    def worker():
        c = db.connect(path)
        try:
            service.reserve(c, 1, "a@b.co", 1)
            with lock:
                ok.append(1)
        except service.SoldOut:
            pass
    ts = [threading.Thread(target=worker) for _ in range(40)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(ok) == 10
