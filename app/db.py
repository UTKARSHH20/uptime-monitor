"""Database access.

One connection per request, closed when the request ends. There is no pool yet:
with a handful of requests a second, connecting each time costs about 10ms and
removes a moving part. Add psycopg_pool when that stops being true, and say so
in the README rather than leaving it implied.
"""

from collections.abc import AsyncIterator

import psycopg
from psycopg.rows import dict_row

from app.config import settings
from app.errors import ApiError


async def get_conn() -> AsyncIterator[psycopg.AsyncConnection]:
    """FastAPI dependency: an open connection, closed at the end of the request.

    A database that cannot be reached is a 503 with the usual error shape, not a
    stack trace. That is what makes GET /health honest: it fails loudly instead
    of quietly succeeding while the database is gone.
    """
    try:
        conn = await psycopg.AsyncConnection.connect(
            settings.database_url, row_factory=dict_row
        )
    except psycopg.OperationalError as exc:
        raise ApiError(503, "database_unavailable", "the database did not answer") from exc

    async with conn:
        # Every timestamp in this database is UTC, so every session says so.
        # Without this, the server's own timezone decides how datetimes come back.
        await conn.execute("SET TIME ZONE 'UTC'")
        yield conn
