"""Every SQL statement the API runs, in one place.

The routes stay readable, and there is exactly one file to look at when a query
is wrong. The API only reads `sites` and the newest row of `checks`, plus
`site_state` for the current status.
"""

from typing import Any

import psycopg


class DuplicateUrl(Exception):
    """Raised when a site with this URL already exists."""


class SitesRepo:
    def __init__(self, conn: psycopg.AsyncConnection) -> None:
        self.conn = conn

    async def ping(self) -> None:
        """Raise if the database does not answer. Used by GET /health."""
        await self.conn.execute("SELECT 1")

    async def create_site(
        self,
        *,
        url: str,
        name: str,
        expected_status: int,
        interval_seconds: int,
    ) -> dict[str, Any]:
        sql = """
            INSERT INTO sites (url, name, expected_status, interval_seconds)
            VALUES (%(url)s, %(name)s, %(expected_status)s, %(interval_seconds)s)
            RETURNING id, url, name, expected_status, interval_seconds, is_active, created_at
        """
        params = {
            "url": url,
            "name": name,
            "expected_status": expected_status,
            "interval_seconds": interval_seconds,
        }
        try:
            cursor = await self.conn.execute(sql, params)
            row = await cursor.fetchone()
        except psycopg.errors.UniqueViolation as exc:
            # The failed INSERT aborted the transaction; clear it before the
            # connection is reused. The request itself ends either way.
            await self.conn.rollback()
            raise DuplicateUrl(url) from exc
        assert row is not None  # RETURNING always gives a row on a successful insert
        return row

    async def list_sites(self, *, limit: int, before_id: int | None = None) -> list[dict[str, Any]]:
        """Sites newest first, each with its state and its newest check.

        A site that has never been checked has status NULL, not 'up': the worker
        has not said anything about it yet, and the dashboard should not pretend
        otherwise.
        """
        sql = """
            SELECT
                s.id,
                s.url,
                s.name,
                s.expected_status,
                s.interval_seconds,
                s.is_active,
                s.created_at,
                st.status,
                COALESCE(st.consecutive_failures, 0) AS consecutive_failures,
                last.checked_at  AS last_checked_at,
                last.status_code AS last_status_code,
                last.latency_ms  AS last_latency_ms
            FROM sites AS s
            LEFT JOIN site_state AS st ON st.site_id = s.id
            LEFT JOIN LATERAL (
                SELECT c.checked_at, c.status_code, c.latency_ms
                FROM checks AS c
                WHERE c.site_id = s.id
                ORDER BY c.checked_at DESC
                LIMIT 1
            ) AS last ON true
            WHERE (CAST(%(before_id)s AS bigint) IS NULL OR s.id < %(before_id)s)
            ORDER BY s.id DESC
            LIMIT %(limit)s
        """
        cursor = await self.conn.execute(sql, {"limit": limit, "before_id": before_id})
        return list(await cursor.fetchall())

    async def get_site(self, site_id: int) -> dict[str, Any] | None:
        sql = """
            SELECT
                s.id,
                s.url,
                s.name,
                s.expected_status,
                s.interval_seconds,
                s.is_active,
                s.created_at,
                st.status,
                COALESCE(st.consecutive_failures, 0) AS consecutive_failures,
                last.checked_at  AS last_checked_at,
                last.status_code AS last_status_code,
                last.latency_ms  AS last_latency_ms
            FROM sites AS s
            LEFT JOIN site_state AS st ON st.site_id = s.id
            LEFT JOIN LATERAL (
                SELECT c.checked_at, c.status_code, c.latency_ms
                FROM checks AS c
                WHERE c.site_id = s.id
                ORDER BY c.checked_at DESC
                LIMIT 1
            ) AS last ON true
            WHERE s.id = %(site_id)s
        """
        cursor = await self.conn.execute(sql, {"site_id": site_id})
        return await cursor.fetchone()

    async def update_site(self, site_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
        if not fields:
            return await self.get_site(site_id)
        allowed = {"name", "expected_status", "interval_seconds", "is_active"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return await self.get_site(site_id)
        set_clause = ", ".join(f"{col} = %({col})s" for col in updates)
        sql = f"""
            UPDATE sites
            SET {set_clause}
            WHERE id = %(site_id)s
            RETURNING id, url, name, expected_status, interval_seconds, is_active, created_at
        """
        cursor = await self.conn.execute(sql, {**updates, "site_id": site_id})
        return await cursor.fetchone()

    async def delete_site(self, site_id: int) -> bool:
        cursor = await self.conn.execute(
            "DELETE FROM sites WHERE id = %(site_id)s RETURNING id",
            {"site_id": site_id},
        )
        return (await cursor.fetchone()) is not None

    async def list_checks(self, site_id: int, *, limit: int) -> list[dict[str, Any]]:
        sql = """
            SELECT id, site_id, checked_at, ok, status_code, latency_ms, error
            FROM checks
            WHERE site_id = %(site_id)s
            ORDER BY checked_at DESC
            LIMIT %(limit)s
        """
        cursor = await self.conn.execute(sql, {"site_id": site_id, "limit": limit})
        return list(await cursor.fetchall())

    async def list_alerts(self, site_id: int, *, limit: int) -> list[dict[str, Any]]:
        sql = """
            SELECT id, site_id, kind, created_at, sent_at, attempts
            FROM alerts
            WHERE site_id = %(site_id)s
            ORDER BY created_at DESC
            LIMIT %(limit)s
        """
        cursor = await self.conn.execute(sql, {"site_id": site_id, "limit": limit})
        return list(await cursor.fetchall())
