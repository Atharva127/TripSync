from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.database import SessionLocal


def get_db() -> Iterator[Session]:
    """Give each request its own session and always close it.

    Closing rolls back anything uncommitted, so a request that fails halfway
    leaves nothing behind. Code that writes must call commit() itself.
    """
    with SessionLocal() as db:
        yield db
