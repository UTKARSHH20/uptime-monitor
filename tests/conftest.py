"""Test setup.

The API tests run against a fake repository, so they need no Postgres and no
network. That is deliberate: they test the routes, the validation and the error
shape, which is what night 0 built. The database tests come with the worker.
"""

from collections.abc import Iterator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.deps import get_repo
from app.main import app
from app.repo import DuplicateUrl

CREATED_AT = datetime(2026, 12, 23, 15, 45, tzinfo=timezone.utc)


class FakeRepo:
    """Stands in for SitesRepo. Same method names, no SQL."""

    def __init__(self) -> None:
        self.sites: list[dict] = []
        self.checks: list[dict] = []
        self.alerts: list[dict] = []
        self.ping_error: Exception | None = None
        self._next_id = 1

    async def ping(self) -> None:
        if self.ping_error is not None:
            raise self.ping_error

    async def create_site(
        self,
        *,
        url: str,
        name: str,
        expected_status: int,
        interval_seconds: int,
    ) -> dict:
        if any(site["url"] == url for site in self.sites):
            raise DuplicateUrl(url)
        row = {
            "id": self._next_id,
            "url": url,
            "name": name,
            "expected_status": expected_status,
            "interval_seconds": interval_seconds,
            "is_active": True,
            "created_at": CREATED_AT,
            "status": None,
            "consecutive_failures": 0,
            "last_checked_at": None,
            "last_status_code": None,
            "last_latency_ms": None,
        }
        self._next_id += 1
        self.sites.insert(0, row)
        return row

    async def list_sites(self, *, limit: int, before_id: int | None = None) -> list[dict]:
        rows = self.sites
        if before_id is not None:
            rows = [row for row in rows if row["id"] < before_id]
        return rows[:limit]

    async def get_site(self, site_id: int) -> dict | None:
        for site in self.sites:
            if site["id"] == site_id:
                return site
        return None

    async def update_site(self, site_id: int, fields: dict) -> dict | None:
        site = await self.get_site(site_id)
        if site is None:
            return None
        site.update(fields)
        return site

    async def delete_site(self, site_id: int) -> bool:
        before = len(self.sites)
        self.sites = [site for site in self.sites if site["id"] != site_id]
        return len(self.sites) < before

    async def list_checks(self, site_id: int, *, limit: int) -> list[dict]:
        rows = [c for c in self.checks if c["site_id"] == site_id]
        return rows[:limit]

    async def list_alerts(self, site_id: int, *, limit: int) -> list[dict]:
        rows = [a for a in self.alerts if a["site_id"] == site_id]
        return rows[:limit]


@pytest.fixture
def repo() -> FakeRepo:
    return FakeRepo()


@pytest.fixture
def client(repo: FakeRepo) -> Iterator[TestClient]:
    app.dependency_overrides[get_repo] = lambda: repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
