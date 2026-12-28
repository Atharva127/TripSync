"""Insert rows directly, for tests that need data without going through the API."""

from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.models import Activity, Expense, ExpenseSplit, Trip, TripMember, User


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
