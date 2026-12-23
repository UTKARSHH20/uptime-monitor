"""Site CRUD and history routes."""

from fastapi import APIRouter, Depends, Query, Response

from app.deps import get_repo
from app.errors import ApiError
from app.models import AlertOut, CheckOut, SiteCreate, SiteOut, SiteSummary, SiteUpdate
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


@router.get(
    "/{site_id}",
    response_model=SiteSummary,
    responses={404: {"description": "Site not found"}},
)
async def get_site(site_id: int, repo: SitesRepo = Depends(get_repo)) -> SiteSummary:
    row = await repo.get_site(site_id)
    if row is None:
        raise ApiError(404, "not_found", "site not found")
    return SiteSummary(**row)


@router.patch(
    "/{site_id}",
    response_model=SiteOut,
    responses={404: {"description": "Site not found"}},
)
async def update_site(
    site_id: int,
    body: SiteUpdate,
    repo: SitesRepo = Depends(get_repo),
) -> SiteOut:
    fields = body.model_dump(exclude_unset=True)
    row = await repo.update_site(site_id, fields)
    if row is None:
        raise ApiError(404, "not_found", "site not found")
    return SiteOut(**row)


@router.delete(
    "/{site_id}",
    status_code=204,
    responses={404: {"description": "Site not found"}},
)
async def delete_site(site_id: int, repo: SitesRepo = Depends(get_repo)) -> Response:
    deleted = await repo.delete_site(site_id)
    if not deleted:
        raise ApiError(404, "not_found", "site not found")
    return Response(status_code=204)


@router.get(
    "/{site_id}/checks",
    response_model=list[CheckOut],
    responses={404: {"description": "Site not found"}},
)
async def list_site_checks(
    site_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    repo: SitesRepo = Depends(get_repo),
) -> list[CheckOut]:
    if await repo.get_site(site_id) is None:
        raise ApiError(404, "not_found", "site not found")
    rows = await repo.list_checks(site_id, limit=limit)
    return [CheckOut(**row) for row in rows]


@router.get(
    "/{site_id}/alerts",
    response_model=list[AlertOut],
    responses={404: {"description": "Site not found"}},
)
async def list_site_alerts(
    site_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    repo: SitesRepo = Depends(get_repo),
) -> list[AlertOut]:
    if await repo.get_site(site_id) is None:
        raise ApiError(404, "not_found", "site not found")
    rows = await repo.list_alerts(site_id, limit=limit)
    return [AlertOut(**row) for row in rows]
