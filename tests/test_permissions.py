"""Trip checks, on test-only routes because the real trip routes come in Phase 3."""

from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_db, require_member, require_owner
from app.core.security import create_token
from app.models import TripMember
from tests.factories import add, make_trip, make_user

trip_app = FastAPI()


@trip_app.get("/trips/{trip_id}", dependencies=[Depends(require_member)])
def member_route():
    return "ok"


@trip_app.delete("/trips/{trip_id}", dependencies=[Depends(require_owner)])
def owner_route():
    return "ok"


@pytest.fixture
def call(db):
    """Call a route as one of three people and return the status code."""
    people = {
        name: make_user(db, f"{name}@example.com")
        for name in ("owner", "member", "outsider")
    }
    trip = make_trip(db, people["owner"])
    add(db, TripMember(trip_id=trip.id, user_id=people["member"].id, role="member"))

    trip_app.dependency_overrides[get_db] = lambda: db
    client = TestClient(trip_app)

    def _call(method: str, person: str, trip_id=trip.id):
        token = create_token(people[person].id, "access")
        return client.request(
            method,
            f"/trips/{trip_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    yield _call
    trip_app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "person", "expected"),
    [
        ("GET", "owner", 200),
        ("GET", "member", 200),
        ("GET", "outsider", 404),
        ("DELETE", "owner", 200),
        ("DELETE", "member", 403),
        ("DELETE", "outsider", 404),
    ],
)
def test_access_by_role(call, method, person, expected):
    assert call(method, person).status_code == expected


def test_outsider_cannot_tell_real_trips_from_missing_ones(call):
    real = call("GET", "outsider")
    missing = call("GET", "outsider", trip_id=uuid4())
    assert real.status_code == missing.status_code == 404
    assert real.json() == missing.json()
