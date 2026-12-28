"""Every error leaves the API in one shape, built by error_response()."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var
from app.core.redis import RedisUnavailable


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any]
    request_id: str | None


class ErrorResponse(BaseModel):
    """Only describes the shape for the API docs."""

    error: ErrorBody


def api_error(
    status_code: int, code: str, message: str, **details: Any
) -> HTTPException:
    """An error with a code that clients can act on, not just text to display.

    A plain HTTPException also works. Its code is then the name of its status, such
    as NOT_FOUND.
    """
    return HTTPException(
        status_code, {"code": code, "message": message, "details": details}
    )


def version_conflict() -> HTTPException:
    return api_error(
        status.HTTP_409_CONFLICT,
        "VERSION_CONFLICT",
        "Someone else changed this. Reload it and try again.",
    )


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = {
        "code": code,
        "message": message,
        "details": details or {},
        "request_id": request_id_var.get(),
    }
    return JSONResponse({"error": body}, status_code, headers)


async def handle_http_error(request: Request, error: StarletteHTTPException):
    if isinstance(error.detail, dict):  # from api_error()
        return error_response(error.status_code, **error.detail, headers=error.headers)
    code = HTTPStatus(error.status_code).name
    return error_response(error.status_code, code, error.detail, headers=error.headers)


async def handle_validation_error(request: Request, error: RequestValidationError):
    # Leaves out "input", which FastAPI's default includes: it can be a password
    fields = [
        {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
        for item in error.errors()
    ]
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "VALIDATION_ERROR",
        "Some of the values sent are not valid.",
        {"fields": fields},
    )


async def handle_stale_data(request: Request, error: StaleDataError):
    """Someone else saved the same record between our load and our commit."""
    return await handle_http_error(request, version_conflict())


async def handle_redis_unavailable(request: Request, error: RedisUnavailable):
    """For the few things that cannot be done without Redis. The rest catch it."""
    return error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "TEMPORARILY_UNAVAILABLE",
        "This is not possible right now. Try again in a few seconds.",
    )
