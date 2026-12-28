from datetime import datetime, time, timedelta
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    CurrentUser,
    DbSession,
    Limit,
    Offset,
    require_member,
)
from app.core.errors import api_error, version_conflict
from app.models import Activity, Trip
from app.schemas.activity import ActivityCreate, ActivityOut, ActivityUpdate
from app.schemas.common import Day

router = APIRouter(
    prefix="/trips/{trip_id}/activities",
    tags=["activities"],
    dependencies=[Depends(require_member)],
)

EXCLUSION_VIOLATION = "23P01"  # PostgreSQL error code


def lock_trip(db: Session, trip_id: UUID) -> None:
    """Make activity changes in one trip take turns, until this one commits.

    Without this, overlapping inserts at the same instant wait for each other, and
    PostgreSQL has to break the deadlock by cancelling them one per second.
    key_share=True still lets others add expenses or members meanwhile.
    """
    query = select(Trip.id).where(Trip.id == trip_id).with_for_update(key_share=True)
    if db.scalar(query) is None:
        # Deleted after require_member checked it
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trip not found")


def find_overlaps(
    db: Session,
    trip_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    ignore_id: UUID | None,
) -> list[str]:
    # Same rule as ex_activity_overlap. Strict < and > allow back to back times.
    query = select(Activity.id).where(
        Activity.trip_id == trip_id,
        Activity.allow_overlap.is_(False),
        Activity.starts_at < ends_at,
        Activity.ends_at > starts_at,
    )
    if ignore_id is not None:
        query = query.where(Activity.id != ignore_id)
    return [str(activity_id) for activity_id in db.scalars(query)]


def overlap_error(conflicts: list[str]) -> HTTPException:
    return api_error(
        status.HTTP_409_CONFLICT,
        "ACTIVITY_OVERLAP",
        "This overlaps with another activity.",
        conflicts=conflicts,
    )


def save(db: Session, activity: Activity) -> ActivityOut:
    """Commit the activity, or raise a 409 listing what it overlaps."""
    if activity.ends_at <= activity.starts_at:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_TIMES",
            "ends_at must be after starts_at.",
        )

    # Copied now, because a rollback clears the values on the object.
    # The ID is None while creating.
    placement = (activity.trip_id, activity.starts_at, activity.ends_at, activity.id)

    if not activity.allow_overlap:
        # no_autoflush: otherwise this query would first save our own change
        with db.no_autoflush:
            conflicts = find_overlaps(db, *placement)
        if conflicts:
            raise overlap_error(conflicts)

    # The lock covers this API. The constraint also covers anything that skips the
    # lock, such as a script or a future endpoint, so it is the real guarantee.
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if error.orig.pgcode != EXCLUSION_VIOLATION:
            raise
        raise overlap_error(find_overlaps(db, *placement)) from None
    return ActivityOut.model_validate(activity)


def get_activity(db: Session, trip_id: UUID, activity_id: UUID) -> Activity:
    # Match the trip too, or a member of one trip could reach another trip's data
    activity = db.scalar(
        select(Activity).where(Activity.id == activity_id, Activity.trip_id == trip_id)
    )
    if activity is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Activity not found")
    return activity


@router.get("")
def list_activities(
    trip_id: UUID,
    db: DbSession,
    day: Annotated[Day | None, Query()] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ActivityOut]:
    query = select(Activity).where(Activity.trip_id == trip_id)
    if day:
        # Worked out here, not in SQL: PostgreSQL does not know every timezone name
        # that Python and browsers use, for example Asia/Calcutta
        zone = ZoneInfo(db.get_one(Trip, trip_id).timezone)
        query = query.where(
            Activity.starts_at >= datetime.combine(day, time.min, zone),
            Activity.starts_at
            < datetime.combine(day + timedelta(days=1), time.min, zone),
        )
    query = query.order_by(Activity.starts_at, Activity.id).limit(limit).offset(offset)
    return [ActivityOut.model_validate(activity) for activity in db.scalars(query)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_activity(
    trip_id: UUID, data: ActivityCreate, user: CurrentUser, db: DbSession
) -> ActivityOut:
    lock_trip(db, trip_id)
    activity = Activity(trip_id=trip_id, created_by=user.id, **data.model_dump())
    db.add(activity)
    return save(db, activity)


@router.patch("/{activity_id}")
def update_activity(
    trip_id: UUID, activity_id: UUID, data: ActivityUpdate, db: DbSession
) -> ActivityOut:
    lock_trip(db, trip_id)
    activity = get_activity(db, trip_id, activity_id)
    if data.version != activity.version:
        raise version_conflict()
    changes = data.model_dump(exclude_unset=True, exclude={"version"})
    for field, value in changes.items():
        setattr(activity, field, value)
    return save(db, activity)


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(trip_id: UUID, activity_id: UUID, db: DbSession) -> None:
    result = db.execute(
        delete(Activity).where(Activity.id == activity_id, Activity.trip_id == trip_id)
    )
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Activity not found")
    db.commit()
