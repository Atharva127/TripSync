import logging
import time
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class RequestLogMiddleware:
    """Gives each request an ID, logs it once, and turns crashes into a clean 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started_at = time.perf_counter()
        # Always our own ID. One sent by the client could be forged or misleading.
        request_id = uuid4().hex
        request_id_var.set(request_id)
        state = scope.setdefault("state", {})
        status: int | None = None

        async def send_and_log(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)
            # Logged here, not after self.app(), because background tasks run
            # before self.app() returns and would count as request time
            if message["type"] == "http.response.body" and not message.get("more_body"):
                fields = {
                    "method": scope["method"],
                    # The pattern, such as /trips/{trip_id}, so requests can be grouped
                    "route": getattr(scope.get("route"), "path", None),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started_at) * 1000, 1),
                    # Set by get_current_user
                    "user_id": state.get("user_id"),
                }
                logger.info("request", extra={"fields": fields})

        try:
            await self.app(scope, receive, send_and_log)
        except Exception:
            logger.exception("unhandled error")
            if status is not None:
                raise  # part of a response is already sent, so it cannot be replaced
            response = error_response(
                500, "INTERNAL_ERROR", "Something went wrong on our side."
            )
            await response(scope, receive, send_and_log)
