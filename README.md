# uptime-monitor

Checks a list of URLs every 60 seconds, records whether each one answered and how
long it took, and emails you when a site goes down or comes back.

**Status: night 0 scaffold.** The schema is written, the API has three routes, and
the tests pass. The worker and the alert state machine are stubs on purpose (see
[What is a stub](#what-is-a-stub)).

---

## What runs today

- `GET /health` returns 200 only when the database answers, 503 when it does not.
- `POST /sites` saves a URL you want watched.
- `GET /sites` lists the sites with their current status and last check.
- `schema.sql` has all five tables with their constraints and indexes.

Nothing checks anything yet. That is nights 2 and 3.

## Stack

| Piece | Why it is there | Cost |
| --- | --- | --- |
| FastAPI | The API. Async Python, short path from a script to a real service. | ₹0 |
| Postgres (Neon) | Real SQL with time-based queries, which is the point of the project. | ₹0 |
| React and Vite (Vercel) | A list, a status dot, a latency chart. | ₹0 |
| A worker process | A second process in the same container, looping every 60 seconds. | ₹0 |
| Docker | One image, two start commands. Makes "the worker is separate" true. | ₹0 |
| GitHub Actions | Tests on every push, and keeps the free service awake. | ₹0 |

## Run it locally

1. `cp .env.example .env`
2. `docker compose up -d db` — starts Postgres and applies `schema.sql` on first run.
3. `python -m venv .venv && source .venv/bin/activate`
4. `pip install -r requirements-dev.txt`
5. `uvicorn app.main:app --reload`
6. Open http://localhost:8000/docs and try the two site routes.

Or run both containers: `docker compose up --build`, which serves the API on
port 8000.

Add a site:

```bash
curl -X POST http://localhost:8000/sites \
  -H 'content-type: application/json' \
  -d '{"url": "https://tranaai.netlify.app", "name": "TranaAI"}'
```

## Endpoints

Night 0 built the first three. The rest are the plan, and each one says which
night it belongs to.

| Method | Path | What it does | Night |
| --- | --- | --- | --- |
| GET | `/health` | 200 only when the database answers, 503 otherwise. | 1 |
| POST | `/sites` | Create a site. Rejects a duplicate URL and a URL that does not parse. | 1 |
| GET | `/sites` | Every site with its status, last latency and last check time. | 1 |
| GET | `/sites/{id}` | One site with its 30-day uptime. | 8 |
| PATCH | `/sites/{id}` | Rename, change the expected status, or pause. | 11 |
| DELETE | `/sites/{id}` | Delete the site and everything hanging off it. | 11 |
| GET | `/sites/{id}/checks` | Raw checks, newest first, limit up to 500 and a before cursor. | 8 |
| GET | `/sites/{id}/stats` | Uptime, average and worst latency for 24 h, 7 d or 30 d. | 8 |
| GET | `/sites/{id}/alerts` | What was actually sent, when, and whether it succeeded. | 6 |
| GET | `/sites/{id}/badge.svg` | The public status badge. The only route without a secret. | 11 |

Conventions: JSON in and out, snake_case, timestamps ISO-8601 in UTC, and one
error shape everywhere:

```json
{"code": "duplicate_url", "message": "a site with this url already exists"}
```

List endpoints take `limit` and a `before_id` cursor. No unbounded queries.

## The database

`schema.sql` is the source of truth. Five tables:

| Table | Holds | Rule |
| --- | --- | --- |
| `sites` | url, name, expected status, interval, active flag | One row per URL. `url` is unique. |
| `checks` | site_id, checked_at, ok, status_code, latency_ms, error | Append only. Deleted after 7 days. Indexed on `(site_id, checked_at desc)`. |
| `site_state` | site_id, status, consecutive_failures, last_change_at | One row per site, updated in place. `status` is `up` or `down`. |
| `hourly_stats` | site_id, hour, checks, failures, avg_latency, max_latency | Unique on `(site_id, hour)`, so the rollup can upsert. |
| `alerts` | site_id, kind, sent_at, attempts | The record of what was sent. `kind` is `down` or `up`. |

Every `site_id` is a foreign key with `ON DELETE CASCADE`, so deleting a site
leaves nothing behind. Timestamps are `timestamptz` and always UTC.

## Project layout

```
.
├── app/                    the API
│   ├── main.py             the FastAPI app, error handlers, routers
│   ├── config.py           settings from the environment
│   ├── db.py               one connection per request
│   ├── repo.py             every SQL statement the API runs
│   ├── models.py           request and response shapes (Pydantic)
│   ├── errors.py           the one error shape
│   ├── deps.py             shared dependencies
│   └── routes/
│       ├── health.py       GET /health
│       └── sites.py        POST /sites, GET /sites
├── worker/
│   └── check_sites.py      STUB: the 60-second loop (nights 2-3)
├── alerts/
│   └── state_machine.py    STUB: the pure decision function (night 5)
├── tests/                  pytest, no database needed
├── schema.sql              the five tables, constraints and indexes
├── docker-compose.yml      Postgres plus the API
├── Dockerfile              one image, two start commands
├── requirements.txt        runtime dependencies, pinned
├── requirements-dev.txt    runtime plus test dependencies, pinned
├── .env.example            copy to .env
└── pyproject.toml          pytest and ruff config
```

## What is a stub

Two files raise `NotImplementedError` on purpose, because you write them and you
have to be able to explain them:

- **`worker/check_sites.py`** — the loop that checks every site, with the
  10-second timeout, the concurrent checks and the advisory lock. Nights 2 and 3.
  Its module docstring lists the rules it has to keep.
- **`alerts/state_machine.py`** — the pure function that decides when to send an
  email. Night 5. Its module docstring lists the transitions.

The `site_state` and `alerts` tables exist in `schema.sql` because the schema is
written in one go. Nothing writes to them yet.

## Tests

```bash
pytest
```

The API tests run against a fake repository, so they need no Postgres. They cover
the three routes, the validation and the error shape. Database tests arrive with
the worker.

## TODO

- [ ] Screenshots: the dashboard, the latency chart, a badge in a README.
- [ ] The badge: `GET /sites/{id}/badge.svg`, embedded in TranaAI and ChatterBox.
- [ ] Deployment: Render (one web service, both processes), Neon (Postgres),
      Vercel (the React build), Resend (email).
- [ ] The keep-awake ping: a GitHub Actions workflow hitting `/health` every 10
      minutes, because a free Render service sleeps after 15 minutes idle.
- [ ] The Neon batching: write raw checks in one batch every 10 minutes so the
      free compute hours last the month.
- [ ] What I would do differently.
- [ ] A two-minute demo recording.

## Honest limits

- A free Render service sleeps after 15 minutes without traffic, and a sleeping
  service stops the worker. The keep-awake ping makes that rare, not impossible.
- Neon's free plan gives 100 compute hours a month. A write every 60 seconds
  burns them in about 16 days, which is why the checks get batched.
- There is no login. It is a single-user tool, and saying so is better than a
  half-built auth system. Put a secret header on the write endpoints before you
  demo it publicly.
- One connection per request, no pool. Fine at this size, and easy to change.
