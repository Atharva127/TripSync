from typing import Any

from fastapi import HTTPException, status


def api_error(
    status_code: int, code: str, message: str, **details: Any
) -> HTTPException:
    """An error with a code that clients can act on, not just text to display."""
    return HTTPException(
        status_code, {"code": code, "message": message, "details": details}
    )


def version_conflict() -> HTTPException:
    return api_error(
        status.HTTP_409_CONFLICT,
        "VERSION_CONFLICT",
        "Someone else changed this. Reload it and try again.",
    )
