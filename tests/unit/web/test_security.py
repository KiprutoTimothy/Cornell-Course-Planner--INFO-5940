import asyncio
from collections.abc import Callable
from typing import Any

from course_planner.web.security import MAX_BODY_BYTES, SecurityMiddleware


def test_body_limit_applies_without_content_length() -> None:
    messages = iter(
        [
            {
                "type": "http.request",
                "body": b"x" * (MAX_BODY_BYTES - 1),
                "more_body": True,
            },
            {"type": "http.request", "body": b"xx", "more_body": False},
        ]
    )
    sent: list[dict[str, Any]] = []
    downstream_called = False

    async def receive() -> dict[str, Any]:
        return next(messages)

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    async def app(
        scope: dict[str, Any],
        receive: Callable[[], Any],
        send: Callable[[dict[str, Any]], Any],
    ) -> None:
        nonlocal downstream_called
        downstream_called = True

    asyncio.run(
        SecurityMiddleware(app)(
            {"type": "http", "headers": []},
            receive,
            send,
        )
    )

    assert not downstream_called
    assert sent[0]["status"] == 413
