"""FastAPI app. Run: uvicorn app.main:app --reload  (docs at /docs)"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import db, service


class EventIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    starts_at: str = Field(description="ISO 8601 date-time")
    capacity: int = Field(gt=0, le=100000)


class ReserveIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    quantity: int = Field(gt=0, le=10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    yield


app = FastAPI(title="Ticket Reservation API", lifespan=lifespan)


def get_conn():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def _wrap(fn, *args):
    try:
        return fn(*args)
    except service.NotFound as e:
        raise HTTPException(404, str(e))
    except service.SoldOut as e:
        raise HTTPException(409, str(e))
    except service.BadState as e:
        raise HTTPException(409, str(e))


@app.post("/events", status_code=201)
def create_event(body: EventIn, conn=Depends(get_conn)):
    cur = conn.execute(
        "INSERT INTO events (name, starts_at, capacity) VALUES (?, ?, ?)",
        (body.name, body.starts_at, body.capacity),
    )
    return _wrap(service.availability, conn, cur.lastrowid)


@app.get("/events/{event_id}")
def get_event(event_id: int, conn=Depends(get_conn)):
    return _wrap(service.availability, conn, event_id)


@app.post("/events/{event_id}/reservations", status_code=201)
def reserve(event_id: int, body: ReserveIn, conn=Depends(get_conn)):
    return _wrap(service.reserve, conn, event_id, body.email, body.quantity)


@app.get("/reservations/{res_id}")
def get_reservation(res_id: int, conn=Depends(get_conn)):
    return _wrap(service.get_reservation, conn, res_id)


@app.post("/reservations/{res_id}/confirm")
def confirm(res_id: int, conn=Depends(get_conn)):
    return _wrap(service.confirm, conn, res_id)


@app.post("/reservations/{res_id}/cancel")
def cancel(res_id: int, conn=Depends(get_conn)):
    return _wrap(service.cancel, conn, res_id)
