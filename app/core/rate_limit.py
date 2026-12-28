import math
import time

from fastapi import HTTPException, Request, status
from redis import Redis

from app.core.errors import api_error
from app.core.redis import RedisUnavailable, use_redis

WINDOW_SECONDS = 60
REQUESTS_PER_WINDOW = 100
LOGINS_PER_WINDOW = 5


def check_rate_limit(who: str, limit: int) -> None:
    """Count this request, and raise a 429 if there were too many this minute."""
    now = time.time()
    window = int(now // WINDOW_SECONDS)
    # The window is part of the key, so each minute starts counting from zero
    key = f"rate:{who}:{window}"

    def count(redis: Redis) -> int:
        # Both or neither: a key without an expiry would stay forever
        with redis.pipeline(transaction=True) as pipeline:
            pipeline.incr(key)
            pipeline.expire(key, WINDOW_SECONDS)
            return pipeline.execute()[0]

    try:
        requests = use_redis(count)
    except RedisUnavailable:
        return  # better to serve everyone than nobody

    if requests > limit:
        raise too_many_requests(math.ceil((window + 1) * WINDOW_SECONDS - now))


def too_many_requests(retry_after: int) -> HTTPException:
    error = api_error(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "RATE_LIMITED",
        "Too many requests. Try again in a moment.",
        retry_after_seconds=retry_after,
    )
    error.headers = {"Retry-After": str(retry_after)}
    return error


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_by_ip(request: Request) -> None:
    """For endpoints that work without signing in."""
    check_rate_limit(f"ip:{client_ip(request)}", REQUESTS_PER_WINDOW)


def limit_logins(request: Request, email: str) -> None:
    """Slow down guessing one person's password, without locking them out elsewhere."""
    who = f"login:{client_ip(request)}:{email.lower()}"
    check_rate_limit(who, LOGINS_PER_WINDOW)
