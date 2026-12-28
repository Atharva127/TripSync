import io
import json
import logging
import os

# Set before importing the app, so tests can never touch the development database
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg2://tripsync:tripsync@127.0.0.1:5434/tripsync_test",
)
# Database 1, because development uses 0
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/1")
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"
os.environ["APP_URL"] = "https://tripsync.test"
os.environ["EMAIL_BACKEND"] = "console"

from collections.abc import Callable, Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from redis import Redis  # noqa: E402
from sqlalchemy import Connection, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.core import redis  # noqa: E402
from app.core.logging import JsonFormatter  # noqa: E402
from app.core.redis import redis_client  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from tests.factories import TripWorld, make_world  # noqa: E402


@pytest.fixture(autouse=True)
def clean_redis() -> None:
    """Forget earlier tests: their rate limits, revoked tokens, and any outage."""
    redis_client.flushdb()
    redis._retry_at = None


def delete_everything() -> None:
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE users, trips CASCADE"))


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def migrated(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    # A run that was killed can leave rows behind, which would confuse this one
    delete_everything()


@pytest.fixture
def connection(migrated: None) -> Iterator[Connection]:
    """One connection whose work is always undone, even if the test commits.

    The outer transaction belongs to the test. commit() and rollback() in a session
    on this connection only affect a savepoint within it.
    """
    with engine.connect() as connection:
        outer = connection.begin()
        yield connection
        outer.rollback()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        yield session


@pytest.fixture
def client(connection: Connection) -> Iterator[TestClient]:
    """Calls the app, with a new session per request as in production."""

    def get_test_db() -> Iterator[Session]:
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    # https, because the client only returns Secure cookies over https
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


@pytest.fixture
def world(db: Session, client: TestClient) -> TripWorld:
    return make_world(db)


@pytest.fixture
def live(migrated):
    """Like world, but committed, so that separate connections can all see it."""
    assert not app.dependency_overrides
    with SessionLocal(expire_on_commit=False) as db:
        world = make_world(db)
        db.commit()
    yield world
    delete_everything()


@pytest.fixture
def logs() -> Iterator[Callable[[], list[dict]]]:
    """Returns a function that gives every log line so far, parsed."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logging.getLogger().addHandler(handler)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logging.getLogger().removeHandler(handler)


@pytest.fixture
def redis_down(monkeypatch: pytest.MonkeyPatch) -> None:
    # Nothing listens on this port
    monkeypatch.setattr(redis, "redis_client", Redis.from_url("redis://127.0.0.1:1"))
