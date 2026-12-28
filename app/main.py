from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException

from app.api import health, pages
from app.api.v1 import activities, auth, expenses, invitations, members, trips
from app.core.errors import (
    ErrorResponse,
    handle_http_error,
    handle_redis_unavailable,
    handle_stale_data,
    handle_validation_error,
)
from app.core.logging import configure_logging
from app.core.middleware import RequestLogMiddleware
from app.core.redis import RedisUnavailable

configure_logging()

# "4XX" replaces FastAPI's own error format in the API docs
app = FastAPI(title="TripSync", responses={"4XX": {"model": ErrorResponse}})
app.add_middleware(RequestLogMiddleware)
app.add_exception_handler(HTTPException, handle_http_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_exception_handler(StaleDataError, handle_stale_data)
app.add_exception_handler(RedisUnavailable, handle_redis_unavailable)
for module in (auth, trips, members, invitations, activities, expenses):
    app.include_router(module.router, prefix="/api/v1")
# Not under /api/v1: see docs/decisions.md
app.include_router(health.router)
app.include_router(pages.router)
