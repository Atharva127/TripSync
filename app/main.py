from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from sqlalchemy.orm.exc import StaleDataError

from app.api.v1 import activities, auth, expenses, members, trips
from app.core.errors import version_conflict

app = FastAPI(title="TripSync")
for module in (auth, trips, members, activities, expenses):
    app.include_router(module.router, prefix="/api/v1")


@app.exception_handler(StaleDataError)
async def lost_the_race(request: Request, error: StaleDataError) -> Response:
    """Someone else saved the same record between our load and our commit."""
    return await http_exception_handler(request, version_conflict())


@app.get("/health")
def health() -> dict[str, str]:
    """The process is up. Deliberately does not touch the database."""
    return {"status": "ok"}
