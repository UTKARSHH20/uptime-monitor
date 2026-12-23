"""The API application.

Run it with:
    uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.errors import ApiError, api_error_handler, validation_error_handler
from app.routes import health, sites

app = FastAPI(
    title="uptime-monitor",
    version="0.1.0",
    description="Checks a list of URLs every 60 seconds and records what happened.",
)

app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)

app.include_router(health.router)
app.include_router(sites.router)
