"""POST /sites and GET /sites.

The rest of the API (detail, patch, delete, checks, stats, alerts, badge) is
nights 4 and 8. Night 0 has the two routes the dashboard cannot work without.
"""

from fastapi import APIRouter, Depends, Query

from app.deps import get_repo
from app.errors import ApiError
from app.models import SiteCreate, SiteOut, SiteSummary
from app.repo import DuplicateUrl, SitesRepo

router = APIRouter(prefix="/sites", tags=["sites"])


@router.post(
    "",
    status_code=201,
    response_model=SiteOut,
    responses={409: {"description": "A site with this URL already exists"}},
)
async def create_site(body: SiteCreate, repo: SitesRepo = Depends(get_repo)) -> SiteOut:
    try:
        row = await repo.create_site(
            url=str(body.url),
            name=body.name,
            expected_status=body.expected_status,
            interval_seconds=body.interval_seconds,
        )
    except DuplicateUrl as exc:
        raise ApiError(409, "duplicate_url", "a site with this url already exists") from exc
    return SiteOut(**row)


@router.get("", response_model=list[SiteSummary])
async def list_sites(
    limit: int = Query(default=50, ge=1, le=200, description="How many sites to return"),
    before_id: int | None = Query(
        default=None,
        ge=1,
        description="Cursor: return only sites with a smaller id, for paging",
    ),
    repo: SitesRepo = Depends(get_repo),
) -> list[SiteSummary]:
    rows = await repo.list_sites(limit=limit, before_id=before_id)
    return [SiteSummary(**row) for row in rows]
