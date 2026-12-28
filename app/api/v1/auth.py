from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession, user_from_token
from app.core.security import TOKEN_LIFETIMES, create_token, password_hash
from app.models import User
from app.schemas.user import AccessToken, LoginRequest, UserCreate, UserOut

router = APIRouter(tags=["auth"])

REFRESH_COOKIE = "refresh_token"
# Clearing a cookie only works with the same attributes it was set with
COOKIE_OPTIONS = {
    "path": "/api/v1/auth",  # not sent with any other request
    "httponly": True,  # page scripts cannot read it
    "secure": True,  # HTTPS only; most browsers also allow localhost
    "samesite": "strict",  # not sent when another site triggers the request
}


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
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


@router.post("/auth/login")
def login(data: LoginRequest, response: Response, db: DbSession) -> AccessToken:
    # lower() on both sides, so this uses the uq_users_email index
    user = db.scalar(
        select(User).where(func.lower(User.email) == func.lower(data.email))
    )
    if user is None or not password_hash.verify(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    response.set_cookie(
        REFRESH_COOKIE,
        create_token(user.id, "refresh"),
        max_age=int(TOKEN_LIFETIMES["refresh"].total_seconds()),
        **COOKIE_OPTIONS,
    )
    return AccessToken(access_token=create_token(user.id, "access"))


@router.post("/auth/refresh")
def refresh(
    db: DbSession, refresh_token: Annotated[str | None, Cookie()] = None
) -> AccessToken:
    # An empty string is not a valid token, so a missing cookie also gets the 401
    user = user_from_token(db, refresh_token or "", "refresh")
    return AccessToken(access_token=create_token(user.id, "access"))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser, response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, **COOKIE_OPTIONS)


@router.get("/users/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
