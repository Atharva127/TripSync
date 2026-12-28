from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import TokenType, read_token
from app.database import SessionLocal
from app.models import TripMember, User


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
    # HTTPBearer itself answers 401 when the Authorization header is missing
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    db: DbSession,
) -> User:
    return user_from_token(db, credentials.credentials, "access")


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


Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
