import os

# Set before importing the app, so tests can never touch the development database
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg2://tripsync:tripsync@localhost:5434/tripsync_test",
)
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough"

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def migrated(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")


@pytest.fixture
def db(migrated: None) -> Iterator[Session]:
    """A session whose work is always undone, even if the test commits.

    The outer transaction belongs to the test. commit() and rollback() inside
    the session only affect a savepoint within it.
    """
    with engine.connect() as connection:
        outer = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        outer.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """Calls the app, which shares the test's session so its work is undone too."""
    app.dependency_overrides[get_db] = lambda: db
    # https, because the client only returns Secure cookies over https
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()
