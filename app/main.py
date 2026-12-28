from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException

from app.api.v1 import activities, auth, expenses, invitations, members, trips
from app.core.errors import (
    ErrorResponse,
    handle_http_error,
    handle_stale_data,
    handle_validation_error,
)
from app.core.logging import configure_logging
from app.core.middleware import RequestLogMiddleware

configure_logging()

# "4XX" replaces FastAPI's own error format in the API docs
app = FastAPI(title="TripSync", responses={"4XX": {"model": ErrorResponse}})
app.add_middleware(RequestLogMiddleware)
app.add_exception_handler(HTTPException, handle_http_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_exception_handler(StaleDataError, handle_stale_data)
for module in (auth, trips, members, invitations, activities, expenses):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    """The process is up. Deliberately does not touch the database."""
    return {"status": "ok"}
