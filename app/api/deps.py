from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import TokenType, read_token
from app.database import SessionLocal
from app.models import Trip, TripMember, User


def get_db() -> Iterator[Session]:
    """Give each request its own session and always close it.

    Closing rolls back anything uncommitted, so a request that fails halfway
    leaves nothing behind. Code that writes must call commit() itself.
    """
    with SessionLocal() as db:
        yield db


DbSession = Annotated[Session, Depends(get_db)]


def user_from_token(db: Session, token: str, token_type: TokenType) -> User:
    """Return the token's user, or a 401 that does not say what was wrong."""
    try:
        user = db.get(User, read_token(token, token_type))
    except jwt.InvalidTokenError:
        user = None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(
    request: Request,
    # HTTPBearer itself answers 401 when the Authorization header is missing
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    db: DbSession,
) -> User:
    user = user_from_token(db, credentials.credentials, "access")
    request.state.user_id = user.id  # for the request log
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_member(trip_id: UUID, user: CurrentUser, db: DbSession) -> TripMember:
    """Allow only people in the trip.

    Outsiders get the same 404 as for a trip that does not exist, so nobody can
    find out which trip IDs are real.
    """
    membership = db.get(TripMember, (trip_id, user.id))
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trip not found")
    return membership


Membership = Annotated[TripMember, Depends(require_member)]


def require_owner(membership: Membership) -> TripMember:
    """Allow only the owner. Outsiders already got a 404 from require_member."""
    if membership.role != "owner":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only the trip owner can do this"
        )
    return membership


Owner = Annotated[TripMember, Depends(require_owner)]


def lock_trip(db: Session, trip_id: UUID) -> None:
    """Make changes that call this take turns within one trip, until they commit.

    What the caller reads after this cannot be changed by another such request.
    key_share=True still lets others add expenses or members meanwhile.
    """
    query = select(Trip.id).where(Trip.id == trip_id).with_for_update(key_share=True)
    if db.scalar(query) is None:
        # Deleted after require_member checked it
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trip not found")


Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
