"""Helpers: rows inserted without going through the API, and signed-in clients."""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.core.security import create_token
from app.main import app
from app.models import (
    Activity,
    Expense,
    ExpenseSplit,
    Invitation,
    Trip,
    TripMember,
    User,
)


def add(db: Session, row):
    db.add(row)
    db.flush()
    return row


def make_user(db: Session, email: str) -> User:
    return add(db, User(email=email, name="Test", password_hash="x"))


def make_trip(db: Session, owner: User) -> Trip:
    trip = add(
        db,
        Trip(
            name="Goa",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 5),
            timezone="Asia/Kolkata",
            currency="INR",
        ),
    )
    add(db, TripMember(trip_id=trip.id, user_id=owner.id, role="owner"))
    return trip


def make_activity(db: Session, trip: Trip, user: User, start: int, end: int, **extra):
    return add(
        db,
        Activity(
            trip_id=trip.id,
            title="Activity",
            starts_at=datetime(2027, 1, 1, start, tzinfo=UTC),
            ends_at=datetime(2027, 1, 1, end, tzinfo=UTC),
            created_by=user.id,
            **extra,
        ),
    )


def make_expense(db: Session, trip: Trip, payer: User, **extra) -> Expense:
    values = {"amount_cents": 10000, "split_type": "equal"} | extra
    return add(
        db,
        Expense(
            trip_id=trip.id,
            paid_by=payer.id,
            description="Dinner",
            spent_on=date(2027, 1, 1),
            **values,
        ),
    )


def make_split(db: Session, expense: Expense, user: User, cents: int = 10000):
    return add(
        db,
        ExpenseSplit(
            expense_id=expense.id,
            trip_id=expense.trip_id,
            user_id=user.id,
            share_cents=cents,
        ),
    )


def make_invitation(db: Session, trip: Trip, inviter: User) -> Invitation:
    return add(
        db,
        Invitation(
            trip_id=trip.id,
            email="invited@example.com",
            token_hash="not a real hash",
            invited_by=inviter.id,
            expires_at=datetime(2100, 1, 1, tzinfo=UTC),
        ),
    )


def client_for(user: User) -> TestClient:
    token = create_token(user.id, "access")
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


@dataclass
class TripWorld:
    """A trip with an owner and a member, plus someone who is not in it."""

    trip: Trip
    owner: User
    member: User
    outsider: User
    as_owner: TestClient
    as_member: TestClient
    as_outsider: TestClient

    @property
    def url(self) -> str:
        return f"/api/v1/trips/{self.trip.id}"


def make_world(db: Session) -> TripWorld:
    people = [
        make_user(db, f"{name}@example.com") for name in ("owner", "member", "outsider")
    ]
    owner, member, _ = people
    trip = make_trip(db, owner)
    add(db, TripMember(trip_id=trip.id, user_id=member.id, role="member"))
    return TripWorld(trip, *people, *(client_for(person) for person in people))


def error_of(response: Response) -> dict:
    """The error body without request_id, which is different every time."""
    error = response.json()["error"]
    assert error.pop("request_id") == response.headers["x-request-id"]
    return error
