"""Request and response shapes. Pydantic validates every body before SQL runs."""

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl


class SiteCreate(BaseModel):
    """POST /sites. A URL that does not parse is rejected here, before the database."""

    url: HttpUrl
    name: str = Field(min_length=1, max_length=100)
    expected_status: int = Field(default=200, ge=100, le=599)
    interval_seconds: int = Field(default=60, ge=10, le=3600)


class SiteOut(BaseModel):
    """The row POST /sites returns."""

    id: int
    url: str
    name: str
    expected_status: int
    interval_seconds: int
    is_active: bool
    created_at: datetime


class SiteSummary(SiteOut):
    """One row of GET /sites: the site, its current state, its newest check."""

    status: str | None = None
    consecutive_failures: int = 0
    last_checked_at: datetime | None = None
    last_status_code: int | None = None
    last_latency_ms: int | None = None


class HealthOut(BaseModel):
    status: str
    database: str
