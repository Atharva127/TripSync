import os

# Set before importing the app, so tests can never touch the development database
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg2://tripsync:tripsync@127.0.0.1:5434/tripsync_test",
)
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Connection  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from tests.factories import TripWorld, make_world  # noqa: E402


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def migrated(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")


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
