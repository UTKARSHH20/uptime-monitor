"""One error shape everywhere: {"code": ..., "message": ...}.

Every failure the API returns uses this, including FastAPI's own request
validation, so a client never has to guess which shape it got.
"""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """An error with a status code, a short machine-readable code, and a message."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message},
    )


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Turn Pydantic's nested errors into the same flat shape."""
    errors = exc.errors()
    first = errors[0] if errors else {}
    location = [str(part) for part in first.get("loc", ()) if part not in ("body", "query")]
    field = ".".join(location) or "body"
    return JSONResponse(
        status_code=422,
        content={
            "code": "validation_error",
            "message": f"{field}: {first.get('msg', 'invalid value')}",
        },
    )
