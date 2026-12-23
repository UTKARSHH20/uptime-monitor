"""The worker: one loop, every site, every 60 seconds.

    python -m worker.check_sites

THIS FILE IS A STUB ON PURPOSE.

You write it yourself on nights 2 and 3, and you have to be able to explain it
in an interview, so there is no implementation here to copy. The contract below
is the part that has to be right; the code is the easy half.

What it has to do (build spec, "The worker, and the rules it has to keep"):
  - One loop for every site, not one process per site, scheduled off the clock so
    a slow run does not push the next one late.
  - A 10-second timeout on every request. A dead site must not hold up the rest.
  - All sites checked at the same time (asyncio.gather), so five slow sites take
    10 seconds, not 50.
  - Each check inside its own try block, recording the kind of failure
    (dns, timeout, tls, connection, status). A 403 from Cloudflare is not a dead
    server, and the dashboard should say which one it was.
  - A Postgres advisory lock at startup, exiting if it cannot take it, so two
    workers cannot run at once during a redeploy.
  - It writes what it saw into `checks` and nothing else. It does not decide
    whether to email. That decision belongs to alerts/state_machine.py.

TODO(night 2): implement run_once(): read the active sites, check each one once,
    insert one row per site into `checks`. Run it by hand. Done when one run
    writes five rows.
TODO(night 3): turn run_once() into the 60-second loop, with the 10-second
    timeout and the concurrent checks. Done when ten minutes of running gives
    ten rows per site.
TODO(night 3): take the advisory lock at startup.
TODO(night 5): pass each result to alerts.state_machine.decide(), save the new
    state, and hand any alert to the sender.
"""

from __future__ import annotations

import asyncio
import socket
import ssl
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import psycopg
from psycopg.rows import dict_row

from app.config import settings

REQUEST_TIMEOUT_SECONDS = 10.0


def _classify_error(exc: Exception) -> str:
    """Map an httpx/network exception to a failure kind (dns, timeout, tls, connection)."""
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"

    # Check the exception chain for DNS or TLS causes wrapped by httpx/httpcore.
    current: BaseException | None = exc
    while current is not None:
        if isinstance(current, socket.gaierror):
            return "dns"
        if isinstance(current, ssl.SSLError):
            return "tls"
        current = current.__cause__ or current.__context__

    return "connection"


async def check_one(client: httpx.AsyncClient, site: dict[str, Any]) -> dict[str, Any]:
    """Check a single site and return a row ready to insert into `checks`.

    Every exception is caught here so one failing site never aborts the batch.
    When the server never responds, status_code and latency_ms are stored as None
    so failed probes do not skew latency statistics.
    """
    site_id = site["id"]
    url = site["url"]
    expected_status = site["expected_status"]
    checked_at = datetime.now(UTC)
    started = time.monotonic()

    try:
        response = await client.get(url)
        latency_ms = max(0, int((time.monotonic() - started) * 1000))
        status_code = response.status_code
        ok = status_code == expected_status
        error = None if ok else f"status: expected {expected_status}, got {status_code}"
        return {
            "site_id": site_id,
            "checked_at": checked_at,
            "ok": ok,
            "status_code": status_code,
            "latency_ms": latency_ms,
            "error": error,
        }
    except Exception as exc:
        kind = _classify_error(exc)
        detail = str(exc) or type(exc).__name__
        return {
            "site_id": site_id,
            "checked_at": checked_at,
            "ok": False,
            "status_code": None,
            "latency_ms": None,
            "error": f"{kind}: {detail}",
        }


async def run_once() -> int:
    """Check every active site once, concurrently. Returns the number of checks written."""
    conn = await psycopg.AsyncConnection.connect(
        settings.database_url, row_factory=dict_row
    )
    async with conn:
        await conn.execute("SET TIME ZONE 'UTC'")
        cursor = await conn.execute(
            "SELECT id, url, expected_status FROM sites WHERE is_active = true ORDER BY id"
        )
        sites = list(await cursor.fetchall())
        if not sites:
            return 0

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
        ) as client:
            results = await asyncio.gather(*(check_one(client, site) for site in sites))

        insert_sql = """
            INSERT INTO checks (site_id, checked_at, ok, status_code, latency_ms, error)
            VALUES (%(site_id)s, %(checked_at)s, %(ok)s, %(status_code)s, %(latency_ms)s, %(error)s)
        """
        async with conn.cursor() as cur:
            await cur.executemany(insert_sql, results)
        await conn.commit()
        return len(results)


async def main() -> None:
    """The forever loop.

    TODO(night 3): implement.
    """
    raise NotImplementedError("night 3: loop every 60 seconds, 10s timeout per request, all sites at once")


if __name__ == "__main__":
    asyncio.run(main())
