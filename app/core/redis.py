from redis import Redis

from app.core.config import settings

# Connects on first use, not here. The short timeouts matter because the app should
# carry on without Redis, not wait for it.
redis_client = Redis.from_url(
    settings.redis_url, socket_connect_timeout=1, socket_timeout=1
)
