import math
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.redis import RedisUnavailable, use_redis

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
        # Unique ID, so a single token can be revoked
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + TOKEN_LIFETIMES[token_type],
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


@dataclass
class Token:
    user_id: UUID
    jti: str
    expires_at: int  # seconds since 1970, as in the token


def read_token(token: str, expected_type: TokenType) -> Token:
    """Check the token, or raise jwt.InvalidTokenError. Does not check revocation."""
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        # Fixed here, never taken from the token, so a caller cannot choose "none"
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "type", "jti", "exp"],
            # "iat" is only information. Clocks get corrected by a second now and
            # then, and a token made just before that would be "from the future".
            "verify_iat": False,
        },
    )
    # Without this, a 7 day refresh token would also work as an access token
    if claims["type"] != expected_type:
        raise jwt.InvalidTokenError("wrong token type")
    return Token(UUID(claims["sub"]), claims["jti"], claims["exp"])


def revoke(token: Token) -> bool:
    """Block the token for the rest of its life. False if it already was blocked.

    NX means "only if the key does not exist". Redis runs one command at a time, so
    of two simultaneous calls exactly one gets True.
    """
    seconds_left = max(1, math.ceil(token.expires_at - time.time()))
    return bool(
        use_redis(
            lambda redis: redis.set(f"revoked:{token.jti}", 1, nx=True, ex=seconds_left)
        )
    )


def is_revoked(token: Token) -> bool:
    try:
        return bool(use_redis(lambda redis: redis.exists(f"revoked:{token.jti}")))
    except RedisUnavailable:
        # Otherwise a Redis outage would sign everyone out. The risk is small,
        # because access tokens live for 30 minutes at most.
        return False
