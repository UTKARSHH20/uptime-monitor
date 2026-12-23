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
import logging
import socket
import ssl
import sys
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import psycopg
from psycopg.rows import dict_row

from alerts.sender import send_alert
from alerts.state_machine import SiteState, decide
from app.config import settings

logger = logging.getLogger("uptime_monitor.worker")

REQUEST_TIMEOUT_SECONDS = 10.0
LOOP_INTERVAL_SECONDS = 60.0
# Fixed 64-bit key used for pg_try_advisory_lock so only one worker runs at a time.
ADVISORY_LOCK_KEY = 42_000_001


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
    """Check every active site once, concurrently, update site_state, and record alerts.

    The checks, state transitions, and alert rows are committed BEFORE attempting
    to send any notification so a delivery failure never loses state.
    Returns the number of checks written.
    """
    conn = await psycopg.AsyncConnection.connect(
        settings.database_url, row_factory=dict_row
    )
    async with conn:
        await conn.execute("SET TIME ZONE 'UTC'")
        cursor = await conn.execute(
            """
            SELECT
                s.id,
                s.url,
                s.name,
                s.expected_status,
                COALESCE(st.status, 'up') AS state_status,
                COALESCE(st.consecutive_failures, 0) AS state_failures
            FROM sites AS s
            LEFT JOIN site_state AS st ON st.site_id = s.id
            WHERE s.is_active = true
            ORDER BY s.id
            """
        )
        sites = list(await cursor.fetchall())
        if not sites:
            return 0

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
        ) as client:
            results = await asyncio.gather(*(check_one(client, site) for site in sites))

        insert_check_sql = """
            INSERT INTO checks (site_id, checked_at, ok, status_code, latency_ms, error)
            VALUES (%(site_id)s, %(checked_at)s, %(ok)s, %(status_code)s, %(latency_ms)s, %(error)s)
        """
        upsert_state_sql = """
            INSERT INTO site_state (site_id, status, consecutive_failures, last_change_at)
            VALUES (%(site_id)s, %(status)s, %(consecutive_failures)s, %(last_change_at)s)
            ON CONFLICT (site_id) DO UPDATE SET
                status = EXCLUDED.status,
                consecutive_failures = EXCLUDED.consecutive_failures,
                last_change_at = COALESCE(EXCLUDED.last_change_at, site_state.last_change_at)
        """
        insert_alert_sql = """
            INSERT INTO alerts (site_id, kind, created_at)
            VALUES (%(site_id)s, %(kind)s, %(created_at)s)
            RETURNING id
        """

        state_updates: list[dict[str, Any]] = []
        pending_alerts: list[dict[str, Any]] = []

        async with conn.cursor() as cur:
            await cur.executemany(insert_check_sql, results)
            for site, result in zip(sites, results, strict=True):
                before = SiteState(
                    status=site["state_status"],
                    consecutive_failures=site["state_failures"],
                )
                decision = decide(before, ok=result["ok"])
                changed = decision.state.status != before.status
                state_updates.append(
                    {
                        "site_id": site["id"],
                        "status": decision.state.status,
                        "consecutive_failures": decision.state.consecutive_failures,
                        "last_change_at": result["checked_at"] if changed else None,
                    }
                )
                if decision.alert is not None:
                    alert_cur = await cur.execute(
                        insert_alert_sql,
                        {
                            "site_id": site["id"],
                            "kind": decision.alert,
                            "created_at": result["checked_at"],
                        },
                    )
                    alert_row = await alert_cur.fetchone()
                    assert alert_row is not None
                    pending_alerts.append(
                        {
                            "alert_id": alert_row["id"],
                            "site_name": site["name"],
                            "url": site["url"],
                            "kind": decision.alert,
                            "error": result["error"],
                        }
                    )
            await cur.executemany(upsert_state_sql, state_updates)
        await conn.commit()

        # Commit happened above. Now attempt delivery and record the outcome.
        for item in pending_alerts:
            try:
                sent = await send_alert(
                    site_name=item["site_name"],
                    url=item["url"],
                    kind=item["kind"],
                    error=item["error"],
                )
            except Exception:
                logger.exception("Failed to send alert id=%s", item["alert_id"])
                sent = False
            await conn.execute(
                """
                UPDATE alerts
                SET attempts = attempts + 1,
                    sent_at = CASE WHEN %(sent)s THEN now() ELSE sent_at END
                WHERE id = %(id)s
                """,
                {"id": item["alert_id"], "sent": sent},
            )
            await conn.commit()

        return len(results)


async def main() -> None:
    """Clock-aligned 60-second worker loop guarded by a Postgres advisory lock."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    lock_conn = await psycopg.AsyncConnection.connect(
        settings.database_url, row_factory=dict_row, autocommit=True
    )
    async with lock_conn:
        cur = await lock_conn.execute(
            "SELECT pg_try_advisory_lock(%(key)s) AS acquired",
            {"key": ADVISORY_LOCK_KEY},
        )
        row = await cur.fetchone()
        if not row or not row["acquired"]:
            logger.error("Another worker already holds advisory lock %s; exiting.", ADVISORY_LOCK_KEY)
            return

        logger.info(
            "Acquired advisory lock %s; starting %.0fs check loop.",
            ADVISORY_LOCK_KEY,
            LOOP_INTERVAL_SECONDS,
        )
        try:
            next_tick = time.monotonic()
            while True:
                try:
                    written = await run_once()
                    logger.info("Check cycle complete: %d checks written.", written)
                except Exception:
                    logger.exception("Check cycle failed; will retry on next tick.")
                next_tick += LOOP_INTERVAL_SECONDS
                delay = max(0.0, next_tick - time.monotonic())
                # If a cycle took longer than the interval, jump forward to avoid burst catch-up.
                if delay == 0.0:
                    next_tick = time.monotonic()
                await asyncio.sleep(delay)
        finally:
            await lock_conn.execute(
                "SELECT pg_advisory_unlock(%(key)s)",
                {"key": ADVISORY_LOCK_KEY},
            )


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
