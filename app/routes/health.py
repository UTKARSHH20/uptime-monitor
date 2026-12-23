"""GET /health.

Returns 200 only when the database answers, 503 when it does not. The keep-awake
ping hits this route, so a broken database fails loudly instead of succeeding
quietly, and the monitor ends up watching itself.
"""

from fastapi import APIRouter, Depends

from app.deps import get_repo
from app.errors import ApiError
from app.models import HealthOut
from app.repo import SitesRepo

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthOut,
    responses={503: {"description": "The database did not answer"}},
)
async def health(repo: SitesRepo = Depends(get_repo)) -> HealthOut:
    try:
        await repo.ping()
    except Exception as exc:  # noqa: BLE001 - any failure to reach the database is a 503
        raise ApiError(
            503,
            "database_unavailable",
            "the database did not answer",
        ) from exc
    return HealthOut(status="ok", database="ok")
