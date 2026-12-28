import logging

from fastapi import APIRouter, status
from redis import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import api_error
from app.core.redis import redis_client
from app.database import engine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """The process is up. Deliberately does not touch the database."""
    return {"status": "ok"}


@router.get("/ready")
def ready() -> dict[str, str]:
    """PostgreSQL and Redis are reachable, so requests can be served."""
    checks = {"database": "ok", "redis": "ok"}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("database is unreachable")
        checks["database"] = "unreachable"
    try:
        redis_client.ping()
    except RedisError:
        logger.exception("redis is unreachable")
        checks["redis"] = "unreachable"

    # Says which one, but not why. This endpoint is public; the log has the cause.
    if "unreachable" in checks.values():
        raise api_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "NOT_READY",
            "A service this API needs is unreachable.",
            **checks,
        )
    return checks
