import logging
import time
from collections.abc import Callable

from redis import Redis, RedisError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Connects on first use, not here
redis_client = Redis.from_url(
    settings.redis_url, socket_connect_timeout=1, socket_timeout=1
)

PAUSE_SECONDS = 10

# When to try Redis again. None while it works.
_retry_at: float | None = None


class RedisUnavailable(Exception):
    """Redis failed just now or a moment ago. Each caller decides what that means."""


def use_redis[T](operation: Callable[[Redis], T]) -> T:
    """Run operation(redis_client), or raise RedisUnavailable.

    After a failure, calls fail at once for PAUSE_SECONDS instead of each waiting for
    the timeout. Then one call tries again while the others still skip Redis.
    """
    global _retry_at
    if _retry_at is not None:
        if time.monotonic() < _retry_at:
            raise RedisUnavailable
        _retry_at = time.monotonic() + PAUSE_SECONDS
    try:
        result = operation(redis_client)
    except RedisError as error:
        _retry_at = time.monotonic() + PAUSE_SECONDS
        fields = {"error": type(error).__name__, "retry_in_seconds": PAUSE_SECONDS}
        logger.warning("redis is unavailable", extra={"fields": fields})
        raise RedisUnavailable from error
    _retry_at = None
    return result
