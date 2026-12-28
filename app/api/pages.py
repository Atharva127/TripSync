"""Serves the files in frontend/, so the pages and the API share one address."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

FRONTEND = Path(__file__).parents[2] / "frontend"
# Types are listed here because Windows can report the wrong one for .js, and browsers
# then refuse to run it. Files that are not listed are not served.
STATIC_FILES = {
    "app.js": "text/javascript",
    "api.js": "text/javascript",
    "format.js": "text/javascript",
    "style.css": "text/css",
}
HEADERS = {
    # The browser runs and loads only our own files, even if a page had a hole that let
    # someone insert a script. form-action: a form can never send itself, so a password
    # cannot end up in the address if our script fails.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    # Without this, browsers may keep using old files after an update
    "Cache-Control": "no-cache",
}

router = APIRouter(include_in_schema=False)


@router.get("/")
@router.get("/invite")  # invite links lead here, see services/invites.py
def page() -> FileResponse:
    return FileResponse(FRONTEND / "index.html", headers=HEADERS)


@router.get("/static/{name}")
def static_file(name: str) -> FileResponse:
    if name not in STATIC_FILES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return FileResponse(FRONTEND / name, media_type=STATIC_FILES[name], headers=HEADERS)
