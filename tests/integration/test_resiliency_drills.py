"""RESILIENCY-14 drills DR-1 to DR-4, DR-7 and DR-8 on the wired app (nfr-design-patterns.md).

The web app runs on the real U1 to U4 services over the fixture snapshot; the chat model is
scripted to fail, recover, stall or return bad output, and the breaker uses a fake clock.
DR-5 (index rebuild) and DR-6 (container restart) are manual drills recorded in the build and
test summary.
"""

import time
from pathlib import Path

import pytest
from fastapi import Request, Response
from fastapi.testclient import TestClient

from course_planner.config import Settings
from course_planner.resilience import BreakerState
from course_planner.web.app import create_app
from course_planner.web.composition import RealServices, build_services
from course_planner.web.dependencies import get_session, session_store
from course_planner.web.session import SessionState, SessionStore
from tests.integration.test_real_services import (
    EMBEDDING_MODEL,
    PLAN_REPLIES,
    SKILLS,
    FakeEmbedder,
    index_dir,  # noqa: F401  (module fixture)
    save_profile,
)
from tests.integration.test_web_shell import extract_csrf
from tests.unit.agent.fakes import ScriptedChatModel, assignments, json_reply, skills, text_reply

UNREACHABLE = "model runtime is not reachable"


class DrillSettings(Settings):
    llm_backoff_seconds: float = 0.0
    llm_timeout_seconds: float = 0.3


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def drill_services(index: Path, model: ScriptedChatModel, clock: Clock) -> RealServices:
    return build_services(
        DrillSettings(embedding_model=EMBEDDING_MODEL),
        index,
        model_factory=lambda thinking: model,
        embedder=FakeEmbedder(),
        clock=clock,
    )


def plan_ready(client: TestClient, model: ScriptedChatModel) -> str:
    """Profile, goal and a first plan, as in a normal session. Returns the CSRF token."""
    csrf = save_profile(client)
    client.post("/profile/courses", data={"completed": "CS 1110", "csrf_token": csrf})
    model.replies[:] = [
        json_reply({"status": "specific", "career": "machine learning engineer"}),
        json_reply({"skills": skills(*SKILLS)}),
    ]
    assert (
        client.post("/career/goal", data={"goal": "ML engineer", "csrf_token": csrf}).status_code
        == 200
    )
    model.replies[:] = list(PLAN_REPLIES)
    assert client.post("/plan", data={"csrf_token": csrf}).status_code == 200
    return csrf


def test_dr1_dr2_model_stops_then_returns(index_dir: Path) -> None:  # noqa: F811
    model, clock = ScriptedChatModel(), Clock()
    services = drill_services(index_dir, model, clock)
    breaker = services.gateway.breaker
    with TestClient(create_app(services.overrides(), fake_service_mode=False)) as client:
        csrf = plan_ready(client, model)
        plan_before = client.get("/export/markdown").text

        # DR-1: the runtime stops. Three failed calls open the breaker.
        model.replies[:] = [ConnectionError("refused")] * 20
        for _ in range(3):
            chat = client.post("/chat", data={"message": "Why CS 2110?", "csrf_token": csrf})
            assert chat.status_code == 503 and UNREACHABLE in chat.text
        assert breaker.state is BreakerState.OPEN
        calls = len(model.calls)
        chat = client.post("/chat", data={"message": "Still there?", "csrf_token": csrf})
        assert chat.status_code == 503 and UNREACHABLE in chat.text
        assert len(model.calls) == calls  # breaker open: the model is not called
        # Deterministic parts keep working and nothing is lost.
        assert client.get("/profile").status_code == 200
        saved = client.post("/profile/constraints", data={"interests": "data", "csrf_token": csrf})
        assert saved.status_code == 200
        assert client.get("/export/markdown").text == plan_before

        # DR-2: the runtime returns; after 30 s the half-open trial succeeds, no restart.
        clock.now += 31
        model.replies[:] = [text_reply("Back again.")]
        chat = client.post("/chat", data={"message": "Hello?", "csrf_token": csrf})
        assert chat.status_code == 200 and "Back again." in chat.text
        assert breaker.state is BreakerState.CLOSED


def test_dr3_slow_model_times_out_without_hanging(index_dir: Path) -> None:  # noqa: F811
    model = ScriptedChatModel()
    services = drill_services(index_dir, model, Clock())

    def stall(messages: object) -> None:
        time.sleep(1.0)  # past the 0.3 s timeout

    with TestClient(create_app(services.overrides(), fake_service_mode=False)) as client:
        csrf = save_profile(client)
        model.replies[:] = [stall] * 3
        start = time.perf_counter()
        goal = client.post("/career/goal", data={"goal": "Data journalist", "csrf_token": csrf})
        elapsed = time.perf_counter() - start

    assert goal.status_code == 503 and UNREACHABLE in goal.text
    assert elapsed < 3 * 0.3 + 2.0  # three bounded attempts, then a generic error


def test_dr4_malformed_output_and_fabricated_codes(index_dir: Path) -> None:  # noqa: F811
    model = ScriptedChatModel()
    services = drill_services(index_dir, model, Clock())
    with TestClient(create_app(services.overrides(), fake_service_mode=False)) as client:
        csrf = save_profile(client)
        model.replies[:] = [text_reply("not json at all")] * 3
        bad = client.post("/career/goal", data={"goal": "Data journalist", "csrf_token": csrf})
        assert bad.status_code == 502 and "could not produce a valid answer" in bad.text
        assert services.gateway.breaker.state is BreakerState.CLOSED  # the model did answer

        model.replies[:] = [
            json_reply({"status": "specific", "career": "machine learning engineer"}),
            json_reply({"skills": skills(*SKILLS)}),
        ]
        client.post("/career/goal", data={"goal": "ML engineer", "csrf_token": csrf})
        fake = json_reply(assignments([("FAKE 9999", "FA27"), ("CS 9998", "SP28")]))
        model.replies[:] = [fake, fake, fake, json_reply({"items": []})]
        plan = client.post("/plan", data={"csrf_token": csrf})

    assert plan.status_code == 200, plan.text
    assert "FAKE 9999" not in plan.text and "CS 9998" not in plan.text
    assert {"FAKE 9999", "CS 9998"} <= set(services.core.grounding.dropped)  # logged


def test_dr7_session_cap_removes_the_longest_idle(tmp_path: Path) -> None:
    store = SessionStore(max_sessions=21)
    ended: list[str] = []
    store.on_remove.append(ended.append)
    app = create_app()

    def own_store(request: Request, response: Response) -> SessionState:
        return store.get_or_create(request, response)

    app.dependency_overrides[get_session] = own_store
    clients = [TestClient(app) for _ in range(22)]
    ids = []
    for client in clients:
        client.get("/profile")
        ids.append(client.cookies.get("course_planner_session"))

    assert len(store._sessions) == 21
    assert ended == [ids[0]]  # the session idle longest
    assert list(tmp_path.iterdir()) == []  # nothing written to disk


def test_dr8_busy_session_gets_still_working(index_dir: Path) -> None:  # noqa: F811
    services = drill_services(index_dir, ScriptedChatModel(), Clock())
    with TestClient(create_app(services.overrides(), fake_service_mode=False)) as client:
        csrf = extract_csrf(client.get("/profile").text)
        session = session_store._sessions[client.cookies["course_planner_session"]]
        import asyncio

        asyncio.run(session.lock.acquire())  # a request is running for this session
        try:
            busy = client.post("/chat", data={"message": "Hi", "csrf_token": csrf})
        finally:
            session.lock.release()

    assert busy.status_code == 409
    assert "Still working on your last request" in busy.text


@pytest.fixture(autouse=True)
def _reset_chat_limits() -> None:
    from course_planner.web.security import chat_rate_limiter

    chat_rate_limiter._buckets.clear()
