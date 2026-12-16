import json
import logging
import secrets
import time
from collections.abc import MutableMapping
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_BODY_BYTES = 64 * 1024
CHAT_WINDOW_SECONDS = 60
CHAT_LIMIT = 10
MAX_RATE_LIMIT_SESSIONS = 512
logger = logging.getLogger("course_planner.web")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
    logger.propagate = False


def verify_csrf(provided: str, expected: str) -> None:
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


class ChatRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, list[float]] = {}

    def check(self, session_id: str) -> bool:
        now = time.monotonic()
        cutoff = now - CHAT_WINDOW_SECONDS
        for key, bucket in list(self._buckets.items()):
            fresh = [stamp for stamp in bucket if stamp >= cutoff]
            if fresh:
                self._buckets[key] = fresh
            else:
                del self._buckets[key]
        timestamps = [stamp for stamp in self._buckets.get(session_id, []) if stamp >= cutoff]
        if len(timestamps) >= CHAT_LIMIT:
            self._buckets[session_id] = timestamps
            return False
        if session_id not in self._buckets and len(self._buckets) >= MAX_RATE_LIMIT_SESSIONS:
            oldest = min(self._buckets, key=lambda key: self._buckets[key][-1])
            del self._buckets[oldest]
        timestamps.append(now)
        self._buckets[session_id] = timestamps
        return True

    def forget(self, session_id: str) -> None:
        self._buckets.pop(session_id, None)


chat_rate_limiter = ChatRateLimiter()


class _BodyTooLarge(Exception):
    pass


class SecurityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        request_id = secrets.token_hex(8)
        scope.setdefault("state", {})["request_id"] = request_id
        status_code = 500
        started_at = time.monotonic()

        async def send_with_headers(message: MutableMapping[str, Any]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_headers = list(message.get("headers", []))
                session_cookie = scope.get("state", {}).get("session_cookie")
                has_session_cookie = any(
                    name.lower() == b"set-cookie" and b"course_planner_session=" in value
                    for name, value in response_headers
                )
                if session_cookie and not has_session_cookie:
                    response_headers.append((b"set-cookie", session_cookie.encode("ascii")))
                response_headers.extend(
                    [
                        (
                            b"content-security-policy",
                            b"default-src 'self'; base-uri 'self'; form-action 'self'; "
                            b"frame-ancestors 'none'",
                        ),
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"strict-origin-when-cross-origin"),
                        (b"cache-control", b"no-store"),
                        (b"x-request-id", request_id.encode("ascii")),
                    ]
                )
                message["headers"] = response_headers
            await send(message)

        async def send_body_limit_response() -> None:
            await send_with_headers(
                {
                    "type": "http.response.start",
                    "status": 413,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                }
            )
            await send_with_headers(
                {"type": "http.response.body", "body": b"Request body too large"}
            )

        if content_length:
            try:
                exceeds_limit = int(content_length) > MAX_BODY_BYTES
            except ValueError:
                exceeds_limit = True
            if exceeds_limit:
                await send_body_limit_response()
                _log_request(scope, request_id, 413, started_at)
                return

        buffered_messages: list[MutableMapping[str, Any]] = []
        received_bytes = 0
        while True:
            message = await receive()
            buffered_messages.append(message)
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > MAX_BODY_BYTES:
                    await send_body_limit_response()
                    _log_request(scope, request_id, 413, started_at)
                    return
                if not message.get("more_body", False):
                    break
            elif message["type"] == "http.disconnect":
                break

        message_index = 0

        async def replay_receive() -> MutableMapping[str, Any]:
            nonlocal message_index
            if message_index < len(buffered_messages):
                message = buffered_messages[message_index]
                message_index += 1
                return message
            return await receive()

        try:
            await self.app(scope, replay_receive, send_with_headers)
        finally:
            _log_request(scope, request_id, status_code, started_at)


def _log_request(scope: Scope, request_id: str, status_code: int, started_at: float) -> None:
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "request_id": request_id,
        "level": "INFO",
        "event": "http_request",
        "method": scope.get("method", ""),
        "status": status_code,
        "duration_ms": round((time.monotonic() - started_at) * 1000, 2),
    }
    logger.info(json.dumps(record, separators=(",", ":")))
