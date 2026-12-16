import asyncio

from starlette.requests import Request
from starlette.responses import Response

from course_planner.web.session import SessionState, SessionStore, acquire_session_lock


def make_request(cookie: str | None = None) -> Request:
    headers = [(b"host", b"testserver")]
    if cookie:
        headers.append((b"cookie", f"course_planner_session={cookie}".encode()))
    return Request({"type": "http", "headers": headers, "method": "GET", "path": "/"})


def test_session_store_creates_http_only_cookie() -> None:
    store = SessionStore()
    response = Response()
    state = store.get_or_create(make_request(), response)

    assert state.session_id
    assert "course_planner_session=" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]


def test_session_store_reuses_cookie() -> None:
    store = SessionStore()
    first = store.get_or_create(make_request(), Response())
    second = store.get_or_create(make_request(first.session_id), Response())

    assert second is first


def test_session_store_evicts_oldest_at_cap() -> None:
    store = SessionStore(max_sessions=2)
    first = store.get_or_create(make_request(), Response())
    second = store.get_or_create(make_request(), Response())
    third = store.get_or_create(make_request(), Response())

    assert third.session_id not in (first.session_id, second.session_id)


def test_session_lock_rejects_a_concurrent_request() -> None:
    async def check_lock() -> tuple[bool, bool]:
        state = SessionState(session_id="test", csrf_token="token")
        first = await acquire_session_lock(state)
        second = await acquire_session_lock(state)
        state.lock.release()
        return first, second

    assert asyncio.run(check_lock()) == (True, False)
