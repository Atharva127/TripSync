from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DbSession, Limit, Membership, Offset, require_member
from app.core.errors import api_error
from app.models import TripMember, User
from app.schemas.trip import MemberOut
from app.services.summary import clear_summary

router = APIRouter(prefix="/trips/{trip_id}/members", tags=["members"])


@router.get("", dependencies=[Depends(require_member)])
def list_members(
    trip_id: UUID, db: DbSession, limit: Limit = 20, offset: Offset = 0
) -> list[MemberOut]:
    rows = db.execute(
        select(
            TripMember.user_id,
            User.name,
            User.email,
            TripMember.role,
            TripMember.joined_at,
        )
        .join(User)
        .where(TripMember.trip_id == trip_id)
        .order_by(TripMember.joined_at, TripMember.user_id)
        .limit(limit)
        .offset(offset)
    )
    return [MemberOut(**row._mapping) for row in rows]


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    trip_id: UUID, user_id: UUID, caller: Membership, db: DbSession
) -> None:
    if caller.role != "owner" and caller.user_id != user_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only the trip owner can remove other people"
        )
    if caller.role == "owner" and caller.user_id == user_id:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "OWNER_CANNOT_LEAVE",
            "The owner cannot leave. Delete the trip instead.",
        )
    try:
        result = db.execute(
            delete(TripMember).where(
                TripMember.trip_id == trip_id, TripMember.user_id == user_id
            )
        )
    except IntegrityError:
        # Foreign keys from expenses and expense_splits still point to this member
        raise api_error(
            status.HTTP_409_CONFLICT,
            "MEMBER_HAS_EXPENSES",
            "This person paid for or shares an expense. Change those first.",
        ) from None
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    db.commit()
    clear_summary(trip_id)
