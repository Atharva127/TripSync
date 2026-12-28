import logging
import time

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

SLOW_QUERY_MS = 200

engine = create_engine(
    settings.database_url,
    # Replaces connections that died while idle, e.g. after a database restart
    pool_pre_ping=True,
    # Without this, a request can wait minutes for an unreachable server
    connect_args={"connect_timeout": 3},
    # Keeps values such as password hashes out of error messages, and so out of logs
    hide_parameters=True,
)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


@event.listens_for(engine, "before_cursor_execute")
def start_timer(conn, cursor, statement, parameters, context, executemany) -> None:
    context.started_at = time.perf_counter()


@event.listens_for(engine, "after_cursor_execute")
def log_slow_query(conn, cursor, statement, parameters, context, executemany) -> None:
    """Log slow SQL without its values. Time spent waiting for a lock counts too."""
    duration_ms = round((time.perf_counter() - context.started_at) * 1000, 1)
    if duration_ms > SLOW_QUERY_MS:
        fields = {"duration_ms": duration_ms, "statement": statement}
        logger.warning("slow query", extra={"fields": fields})
