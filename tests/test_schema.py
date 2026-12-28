"""Rules the database enforces on its own, whatever the Python code does."""

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Expense, ExpenseSplit, Trip, TripMember, User
from tests.factories import (
    add,
    make_activity,
    make_expense,
    make_split,
    make_trip,
    make_user,
)


def assert_rejected_by(constraint: str, error: pytest.ExceptionInfo[IntegrityError]):
    """Check which rule fired, so a test cannot pass for the wrong reason."""
    assert error.value.orig.diag.constraint_name == constraint


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db, "owner@example.com")


@pytest.fixture
def outsider(db: Session) -> User:
    return make_user(db, "outsider@example.com")


@pytest.fixture
def trip(db: Session, owner: User) -> Trip:
    return make_trip(db, owner)


def test_email_is_unique_ignoring_case(db, owner):
    with pytest.raises(IntegrityError) as error:
        make_user(db, "OWNER@example.com")
    assert_rejected_by("uq_users_email", error)


def test_trip_has_only_one_owner(db, trip, outsider):
    with pytest.raises(IntegrityError) as error:
        add(db, TripMember(trip_id=trip.id, user_id=outsider.id, role="owner"))
    assert_rejected_by("uq_one_owner", error)


def test_overlapping_activities_are_rejected(db, trip, owner):
    make_activity(db, trip, owner, 10, 12)
    with pytest.raises(IntegrityError) as error:
        make_activity(db, trip, owner, 11, 13)
    assert_rejected_by("ex_activity_overlap", error)


def test_back_to_back_activities_are_allowed(db, trip, owner):
    make_activity(db, trip, owner, 10, 12)
    make_activity(db, trip, owner, 12, 13)


def test_overlap_is_allowed_when_requested(db, trip, owner):
    make_activity(db, trip, owner, 10, 12)
    make_activity(db, trip, owner, 11, 13, allow_overlap=True)


def test_overlap_in_another_trip_is_allowed(db, trip, owner):
    make_activity(db, trip, owner, 10, 12)
    make_activity(db, make_trip(db, owner), owner, 10, 12)


def test_payer_must_be_a_member(db, trip, outsider):
    with pytest.raises(IntegrityError) as error:
        make_expense(db, trip, outsider)
    assert_rejected_by("expenses_trip_id_paid_by_fkey", error)


def test_everyone_in_a_split_must_be_a_member(db, trip, owner, outsider):
    expense = make_expense(db, trip, owner)
    with pytest.raises(IntegrityError) as error:
        make_split(db, expense, outsider)
    assert_rejected_by("expense_splits_trip_id_user_id_fkey", error)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"amount_cents": 0}, "expenses_amount_cents_check"),
        ({"split_type": "random"}, "expenses_split_type_check"),
    ],
)
def test_invalid_expense_values_are_rejected(db, trip, owner, values, constraint):
    with pytest.raises(IntegrityError) as error:
        make_expense(db, trip, owner, **values)
    assert_rejected_by(constraint, error)


def test_member_with_expenses_cannot_be_removed(db, trip, owner):
    make_expense(db, trip, owner)
    with pytest.raises(IntegrityError) as error:
        db.execute(delete(TripMember).where(TripMember.trip_id == trip.id))
    assert_rejected_by("expenses_trip_id_paid_by_fkey", error)


def test_trip_with_splits_cannot_be_deleted_in_one_step(db, trip, owner):
    # The splits block it: members are removed while splits still point to them
    make_split(db, make_expense(db, trip, owner), owner)
    with pytest.raises(IntegrityError) as error:
        db.execute(delete(Trip).where(Trip.id == trip.id))
    assert_rejected_by("expense_splits_trip_id_user_id_fkey", error)


def test_trip_deletes_after_its_expenses(db, trip, owner):
    make_split(db, make_expense(db, trip, owner), owner)

    db.execute(delete(Expense).where(Expense.trip_id == trip.id))
    db.execute(delete(Trip).where(Trip.id == trip.id))

    for model in (Trip, TripMember, Expense, ExpenseSplit):
        assert db.scalar(select(func.count()).select_from(model)) == 0
