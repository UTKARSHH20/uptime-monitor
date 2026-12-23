"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator

import psycopg
from fastapi import Depends

from app.db import get_conn
from app.repo import SitesRepo


async def get_repo(conn: psycopg.AsyncConnection = Depends(get_conn)) -> AsyncIterator[SitesRepo]:
    """The repository the routes talk to.

    Tests override this one dependency with a fake, which is why the API tests
    need no database.
    """
    yield SitesRepo(conn)
