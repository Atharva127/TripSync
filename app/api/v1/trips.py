from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, select

from app.api.deps import (
    CurrentUser,
    DbSession,
    Limit,
    Offset,
    require_member,
    require_owner,
)
from app.core.errors import api_error, version_conflict
from app.models import Expense, Trip, TripMember
from app.schemas.common import ShortText
from app.schemas.summary import SummaryOut
from app.schemas.trip import TripCreate, TripOut, TripUpdate
from app.services.summary import clear_summary, get_summary_json

router = APIRouter(prefix="/trips", tags=["trips"])


def check_dates(start: date, end: date) -> None:
    if end < start:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_DATES",
            "end_date must not be before start_date.",
        )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_trip(data: TripCreate, user: CurrentUser, db: DbSession) -> TripOut:
    check_dates(data.start_date, data.end_date)
    trip = Trip(**data.model_dump())
    db.add(trip)
    db.flush()  # gives the trip its ID without committing yet
    db.add(TripMember(trip_id=trip.id, user_id=user.id, role="owner"))
    # One commit for both, so a trip without an owner can never exist
    db.commit()
    return TripOut.model_validate(trip)


@router.get("")
def list_trips(
    user: CurrentUser,
    db: DbSession,
    from_date: date | None = None,
    to_date: date | None = None,
    destination: Annotated[ShortText | None, Query()] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[TripOut]:
    query = select(Trip).join(TripMember).where(TripMember.user_id == user.id)
    if from_date:
        query = query.where(Trip.end_date >= from_date)
    if to_date:
        query = query.where(Trip.start_date <= to_date)
    if destination:
        # autoescape: treat % and _ in the search text as ordinary characters
        query = query.where(Trip.destination.icontains(destination, autoescape=True))
    # id breaks ties, so rows cannot swap between pages
    query = query.order_by(Trip.start_date, Trip.id).limit(limit).offset(offset)
    return [TripOut.model_validate(trip) for trip in db.scalars(query)]


@router.get("/{trip_id}", dependencies=[Depends(require_member)])
def get_trip(trip_id: UUID, db: DbSession) -> TripOut:
    return TripOut.model_validate(db.get_one(Trip, trip_id))


@router.get(
    "/{trip_id}/summary",
    # Runs before the function, so also before the cache is read
    dependencies=[Depends(require_member)],
    response_model=SummaryOut,
)
def get_trip_summary(trip_id: UUID, db: DbSession) -> Response:
    """Activities by day, total spent and balances. At most 60 seconds old."""
    summary, from_cache = get_summary_json(db, trip_id)
    # Sent as it is. Parsing it only to write the same JSON again would cost more
    # than the cache saves.
    return Response(
        summary,
        media_type="application/json",
        headers={"X-Cache": "hit" if from_cache else "miss"},
    )


@router.patch("/{trip_id}", dependencies=[Depends(require_owner)])
def update_trip(trip_id: UUID, data: TripUpdate, db: DbSession) -> TripOut:
    trip = db.get_one(Trip, trip_id)
    # Catches edits made since the client loaded the trip. An edit that lands
    # between here and commit() raises StaleDataError, handled in main.py.
    if data.version != trip.version:
        raise version_conflict()
    changes = data.model_dump(exclude_unset=True, exclude={"version"})
    for field, value in changes.items():
        setattr(trip, field, value)
    check_dates(trip.start_date, trip.end_date)
    db.commit()
    clear_summary(trip_id)
    return TripOut.model_validate(trip)


@router.delete(
    "/{trip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_owner)],
)
def delete_trip(trip_id: UUID, db: DbSession) -> None:
    # Lock the trip first. Adding an expense needs a share lock on the trip, so
    # nobody can slip one in between the two deletes below.
    db.execute(select(Trip.id).where(Trip.id == trip_id).with_for_update())
    # Expenses first: see "Deleting a trip" in docs/decisions.md
    db.execute(delete(Expense).where(Expense.trip_id == trip_id))
    db.execute(delete(Trip).where(Trip.id == trip_id))
    db.commit()
    clear_summary(trip_id)
