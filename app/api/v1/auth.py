from contextlib import suppress
from typing import Annotated

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import AccessToken, CurrentUser, DbSession, invalid_token
from app.core.rate_limit import limit_by_ip, limit_logins
from app.core.security import (
    TOKEN_LIFETIMES,
    create_token,
    password_hash,
    read_token,
    revoke,
)
from app.models import User
from app.schemas.user import AccessTokenOut, LoginRequest, UserCreate, UserOut

router = APIRouter(tags=["auth"])

REFRESH_COOKIE = "refresh_token"
# Clearing a cookie only works with the same attributes it was set with
COOKIE_OPTIONS = {
    "path": "/api/v1/auth",  # not sent with any other request
    "httponly": True,  # page scripts cannot read it
    "secure": True,  # HTTPS only; most browsers also allow localhost
    "samesite": "strict",  # not sent when another site triggers the request
}


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip)],
)
def register(data: UserCreate, db: DbSession) -> UserOut:
    user = User(
        email=data.email,
        name=data.name,
        password_hash=password_hash.hash(data.password),
    )
    db.add(user)
    # No "is it taken?" query first: two requests could both pass it.
    # The unique index on lower(email) decides.
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This email is already registered"
        ) from None
    return UserOut.model_validate(user)


@router.post("/auth/login", dependencies=[Depends(limit_by_ip)])
def login(
    data: LoginRequest, request: Request, response: Response, db: DbSession
) -> AccessTokenOut:
    limit_logins(request, data.email)
    # lower() on both sides, so this uses the uq_users_email index
    user = db.scalar(
        select(User).where(func.lower(User.email) == func.lower(data.email))
    )
    if user is None or not password_hash.verify(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return sign_in(user, response)


def sign_in(user: User, response: Response) -> AccessTokenOut:
    """Put a new refresh token in the cookie and return a new access token."""
    response.set_cookie(
        REFRESH_COOKIE,
        create_token(user.id, "refresh"),
        max_age=int(TOKEN_LIFETIMES["refresh"].total_seconds()),
        **COOKIE_OPTIONS,
    )
    return AccessTokenOut(access_token=create_token(user.id, "access"))


@router.post("/auth/refresh", dependencies=[Depends(limit_by_ip)])
def refresh(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> AccessTokenOut:
    try:
        # An empty string is not a valid token, so a missing cookie also gets the 401
        token = read_token(refresh_token or "", "refresh")
    except jwt.InvalidTokenError:
        raise invalid_token() from None
    user = db.get(User, token.user_id)
    if user is None:
        raise invalid_token()
    # Revoking is also the check: it says False if the token was used before.
    # Checking first and revoking after would let two requests both pass.
    # If Redis is down this becomes a 503, because going on would accept tokens that
    # were already used or signed out.
    if not revoke(token):
        raise invalid_token()
    return sign_in(user, response)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    token: AccessToken,
    response: Response,
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> None:
    # If Redis is down this becomes a 503, because saying "signed out" would be untrue.
    # The refresh token goes first: if that fails, the access token still works, so the
    # client can try again.
    with suppress(jwt.InvalidTokenError):  # missing or expired: nothing to revoke
        revoke(read_token(refresh_token or "", "refresh"))
    revoke(token)
    response.delete_cookie(REFRESH_COOKIE, **COOKIE_OPTIONS)


@router.get("/users/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
