# Ticket Reservation API

A REST API for reserving event tickets without ever overselling, built with FastAPI and SQLite.

## How it works

1. Create an event with a capacity.
2. Reserve tickets. This creates a **hold** that lasts 5 minutes.
3. Confirm the hold to buy, or cancel it. An unconfirmed hold expires and its tickets go back on sale.

**Overselling prevention:** the availability check and the insert run inside one `BEGIN IMMEDIATE` SQLite transaction, which takes the write lock first. Two requests racing for the last ticket are serialized, so one wins and the other gets `409`. A test fires 40 concurrent reservations at a 10-seat event and asserts exactly 10 succeed.

**Expiry** is computed at read time (held rows past `expires_at` don't count), so no background job is needed.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/events` | Create an event (`name`, `starts_at`, `capacity`) |
| GET | `/events/{id}` | Event details with live `available` count |
| POST | `/events/{id}/reservations` | Hold 1 to 10 tickets (`email`, `quantity`) |
| GET | `/reservations/{id}` | Reservation status |
| POST | `/reservations/{id}/confirm` | Confirm a live hold |
| POST | `/reservations/{id}/cancel` | Cancel and release tickets |

Errors: `404` not found, `409` sold out or invalid state (expired hold, already cancelled), `422` validation.

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Interactive docs at http://127.0.0.1:8000/docs.

```bash
curl -X POST localhost:8000/events -H 'content-type: application/json' \
  -d '{"name":"Spring Concert","starts_at":"2027-04-01T19:00:00","capacity":100}'
curl -X POST localhost:8000/events/1/reservations -H 'content-type: application/json' \
  -d '{"email":"me@example.com","quantity":2}'
curl -X POST localhost:8000/reservations/1/confirm
```

## Tests

```bash
pytest
```

## Next steps

- Auth and per-user reservation lookups.
- Idempotency keys on reserve and confirm.
- Move to Postgres (use `SELECT ... FOR UPDATE` on the event row for the same guarantee).
