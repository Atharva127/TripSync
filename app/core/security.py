from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

ALGORITHM = "HS256"

TokenType = Literal["access", "refresh"]
TOKEN_LIFETIMES: dict[TokenType, timedelta] = {
    "access": timedelta(minutes=30),
    "refresh": timedelta(days=7),
}

password_hash = PasswordHash.recommended()  # Argon2id, with a random salt per hash


def create_token(user_id: UUID, token_type: TokenType) -> str:
    """Sign a token. It is signed, not encrypted: anyone holding it can read it."""
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "type": token_type,
        # Unique ID, so a single token can be revoked (used from Phase 6)
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + TOKEN_LIFETIMES[token_type],
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def read_token(token: str, expected_type: TokenType) -> UUID:
    """Return the user ID, or raise jwt.InvalidTokenError if the token is no good."""
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        # Fixed here, never taken from the token, so a caller cannot choose "none"
        algorithms=[ALGORITHM],
        options={"require": ["sub", "type", "jti", "exp"]},
    )
    # Without this, a 7 day refresh token would also work as an access token
    if claims["type"] != expected_type:
        raise jwt.InvalidTokenError("wrong token type")
    return UUID(claims["sub"])
