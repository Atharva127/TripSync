from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, Owner, lock_trip
from app.core.errors import api_error
from app.models import Invitation, Trip, TripMember, User
from app.schemas.invitation import InvitationAccept, InvitationCreate, InvitationOut
from app.schemas.trip import TripOut
from app.services.invites import hash_token, renew, send_invite
from app.services.summary import clear_summary

router = APIRouter(tags=["invitations"])


def save_and_send(
    db: Session,
    tasks: BackgroundTasks,
    invitation: Invitation,
    token: str,
    inviter: User,
) -> InvitationOut:
    db.flush()  # gives a new invitation its ID
    trip = db.get_one(Trip, invitation.trip_id)
    email = (invitation.id, invitation.email, token, inviter.name, trip.name)
    result = InvitationOut.model_validate(invitation)
    # Commit last. The session stays open until the email is sent, and touching it
    # after this would hold a database connection for that whole time.
    db.commit()
    # Only now, so nobody can get a link to an invitation that was never saved
    tasks.add_task(send_invite, *email)
    return result


@router.post("/trips/{trip_id}/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(
    trip_id: UUID,
    data: InvitationCreate,
    owner: Owner,
    user: CurrentUser,
    db: DbSession,
    tasks: BackgroundTasks,
) -> InvitationOut:
    # Creating, resending and accepting all lock the trip, so the checks below
    # still hold when we commit
    lock_trip(db, trip_id)
    email = func.lower(data.email)
    if db.scalar(
        select(User.id)
        .join(TripMember)
        .where(TripMember.trip_id == trip_id, func.lower(User.email) == email)
    ):
        raise api_error(
            status.HTTP_409_CONFLICT, "ALREADY_MEMBER", "This person is in the trip."
        )
    open_invite = db.scalar(
        select(Invitation.id).where(
            Invitation.trip_id == trip_id,
            func.lower(Invitation.email) == email,
            Invitation.accepted_at.is_(None),
        )
    )
    if open_invite:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INVITE_EXISTS",
            "This person is already invited. Resend the invitation instead.",
            invitation_id=str(open_invite),
        )
    invitation = Invitation(trip_id=trip_id, email=data.email, invited_by=user.id)
    token = renew(invitation)
    db.add(invitation)
    return save_and_send(db, tasks, invitation, token, user)


@router.post("/trips/{trip_id}/invitations/{invite_id}/resend")
def resend_invitation(
    trip_id: UUID,
    invite_id: UUID,
    owner: Owner,
    user: CurrentUser,
    db: DbSession,
    tasks: BackgroundTasks,
) -> InvitationOut:
    lock_trip(db, trip_id)
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invite_id, Invitation.trip_id == trip_id
        )
    )
    if invitation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    reject_if_used(invitation)
    return save_and_send(db, tasks, invitation, renew(invitation), user)


@router.post("/invitations/accept")
def accept_invitation(
    data: InvitationAccept, user: CurrentUser, db: DbSession
) -> TripOut:
    token_hash = hash_token(data.token)
    not_found = HTTPException(
        status.HTTP_404_NOT_FOUND,
        "This invitation does not exist or was replaced by a newer one",
    )
    # Two steps: find the trip, then read the invitation once the trip is locked
    trip_id = db.scalar(
        select(Invitation.trip_id).where(Invitation.token_hash == token_hash)
    )
    if trip_id is None:
        raise not_found
    lock_trip(db, trip_id)
    invitation = db.scalar(
        select(Invitation).where(Invitation.token_hash == token_hash)
    )
    if invitation is None:
        raise not_found

    if invitation.email.lower() != user.email.lower():
        raise api_error(
            status.HTTP_403_FORBIDDEN,
            "INVITE_WRONG_EMAIL",
            "This invitation was sent to a different email address.",
        )
    reject_if_used(invitation)
    if invitation.expires_at <= datetime.now(UTC):
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INVITE_EXPIRED",
            "This invitation has expired. Ask the trip owner to resend it.",
        )

    invitation.accepted_at = datetime.now(UTC)
    db.add(TripMember(trip_id=trip_id, user_id=user.id, role="member"))
    db.commit()
    clear_summary(trip_id)  # the balances list every member
    return TripOut.model_validate(db.get_one(Trip, trip_id))


def reject_if_used(invitation: Invitation) -> None:
    if invitation.accepted_at is not None:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INVITE_USED",
            "This invitation was already accepted.",
        )
