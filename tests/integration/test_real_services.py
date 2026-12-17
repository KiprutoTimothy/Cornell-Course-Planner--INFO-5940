"""The web app on the real U1 to U4 services (U4 to U5 integration plan, Step 6).

The catalog index is built from the fixture snapshot; search, grounding, the prerequisite
engine, the planner and U4's services are real. Only the chat model is scripted (mocking
policy), and the embedder is a fixed fake so no model download is needed.
"""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from course_planner.catalog import CatalogStore
from course_planner.catalog.index import IndexBuilder
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.config import Settings
from course_planner.planner import RelaxOption
from course_planner.web.app import create_app
from course_planner.web.composition import RealServices, build_services
from course_planner.web.real_services import conflict_view, relax_label
from course_planner.web.session import SessionStore
from tests.integration.test_web_shell import extract_csrf
from tests.unit.agent.fakes import (
    ScriptedChatModel,
    assignments,
    json_reply,
    skills,
    text_reply,
)

EMBEDDING_MODEL = "test-model"
SKILLS = ("programming", "algorithms", "machine learning", "statistics", "data", "systems")
PLAN_REPLIES = [json_reply(assignments([]))] * 3 + [json_reply({"items": []})]
PLAN_CODE = re.compile(r"<h3>([A-Z]{2,5} \d{4}) — ")


class FakeEmbedder:
    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in documents]


class FastSettings(Settings):
    """U1 settings plus the U4 retry values, so failing model calls do not wait."""

    llm_backoff_seconds: float = 0.0
    llm_timeout_seconds: float = 5.0


@pytest.fixture(scope="module")
def index_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("index")
    snapshot = SnapshotStore(Path("tests/fixtures/snapshot"))
    IndexBuilder(snapshot, path, FakeEmbedder(), EMBEDDING_MODEL).build()
    return path


def services_for(index_dir: Path, model: ScriptedChatModel) -> RealServices:
    return build_services(
        FastSettings(embedding_model=EMBEDDING_MODEL),
        index_dir,
        model_factory=lambda thinking: model,
        embedder=FakeEmbedder(),
    )


def client_for(services: RealServices) -> TestClient:
    return TestClient(create_app(services.overrides(), fake_service_mode=False))


def save_profile(client: TestClient) -> str:
    csrf = extract_csrf(client.get("/profile").text)
    saved = client.post(
        "/profile",
        data={
            "student_type": "undergraduate",
            "program": "Computer Science",
            "college": "Engineering",
            "year": "Sophomore",
            "graduation_term": "SP28",
            "credit_min": "3",
            "credit_max": "12",
            "csrf_token": csrf,
        },
    )
    assert saved.status_code == 200, saved.text
    return csrf


def test_missing_index_fails_with_build_instructions(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"build_index\.py"):
        build_services(FastSettings(), tmp_path)


def test_journey_profile_goal_plan_chat_export(index_dir: Path) -> None:
    model = ScriptedChatModel()
    services = services_for(index_dir, model)
    catalog = CatalogStore(index_dir / "catalog.sqlite3")
    with client_for(services) as client:
        csrf = save_profile(client)
        courses = client.post(
            "/profile/courses",
            data={"completed": "cs1110, FAKE 9999", "in_progress": "", "csrf_token": csrf},
        )
        assert courses.status_code == 200
        assert "CS 1110" in courses.text
        assert "FAKE 9999" in courses.text  # reported as unknown, never kept

        model.replies[:] = [
            json_reply({"status": "specific", "career": "machine learning engineer"}),
            json_reply({"skills": skills(*SKILLS)}),
        ]
        goal = client.post("/career/goal", data={"goal": "ML engineer", "csrf_token": csrf})
        assert goal.status_code == 200, goal.text
        assert "Mapping source: ai-generated" in goal.text
        assert "machine learning" in goal.text

        model.replies[:] = list(PLAN_REPLIES)
        plan = client.post("/plan", data={"csrf_token": csrf})
        assert plan.status_code == 200, plan.text
        if 'data-testid="plan-result"' in plan.text:
            assert "Advisory only" in plan.text
            shown = PLAN_CODE.findall(plan.text)
            assert all(catalog.has_course(code) for code in shown)  # NFR-2.1
        else:
            assert 'data-testid="plan-conflict"' in plan.text
            assert 'name="choice" value="relax:' in plan.text

        model.replies[:] = [text_reply("Your plan follows the skills you chose. See FAKE 1234.")]
        chat = client.post("/chat", data={"message": "Why this plan?", "csrf_token": csrf})
        assert chat.status_code == 200, chat.text
        assert "FAKE 1234" not in chat.text  # grounded (FR-4.5)

        export = client.get("/export/markdown")
        assert export.status_code == 200
        assert "## Plan" in export.text
        assert "machine learning engineer" in export.text
        assert "Advisory only" in export.text


def test_model_runtime_down_shows_public_message(index_dir: Path) -> None:
    model = ScriptedChatModel()
    services = services_for(index_dir, model)
    with client_for(services) as client:
        csrf = save_profile(client)
        model.replies[:] = [ConnectionError("refused")] * 10
        goal = client.post("/career/goal", data={"goal": "Data journalist", "csrf_token": csrf})

    assert goal.status_code == 503
    assert "model runtime is not reachable" in goal.text
    assert "refused" not in goal.text  # no exception text reaches the page


def test_step_out_of_order_and_bad_constraints(index_dir: Path) -> None:
    services = services_for(index_dir, ScriptedChatModel())
    with client_for(services) as client:
        csrf = extract_csrf(client.get("/profile").text)
        early = client.post("/plan", data={"csrf_token": csrf})
        save_profile(client)
        bad = client.post(
            "/profile/constraints", data={"fixed_courses": "CS 2110", "csrf_token": csrf}
        )
        good = client.post(
            "/profile/constraints",
            data={
                "fixed_courses": "cs 2110: fa27",
                "unavailable_terms": "sp27",
                "csrf_token": csrf,
            },
        )
        page = client.get("/profile")

    assert early.status_code == 422
    assert "complete the previous step" in early.text
    assert bad.status_code == 422
    assert "CS 4780: FA27" in bad.text
    assert good.status_code == 200, good.text
    assert "CS 2110: FA27" in page.text
    assert "SP27" in page.text


def test_checklist_and_deep_health(index_dir: Path) -> None:
    model = ScriptedChatModel()
    services = services_for(index_dir, model)
    with client_for(services) as client:
        save_profile(client)
        checklist = client.get("/prerequisites/CS 2110")
        confirmed = client.get("/prerequisites/confirmed")
        model.replies[:] = [text_reply("pong")]
        deep = client.get("/health/deep")

    assert checklist.status_code == 200
    assert 'data-testid="checklist"' in checklist.text
    assert confirmed.status_code == 200
    assert deep.status_code == 200, deep.text
    assert deep.json()["detail"]["model"] == "ok"
    assert deep.json()["detail"]["sqlite"] == "ok"


def test_resolve_rejects_unknown_choice(index_dir: Path) -> None:
    services = services_for(index_dir, ScriptedChatModel())
    import asyncio

    from course_planner.web.session import SessionState

    session = SessionState(session_id="s", csrf_token="t")
    with pytest.raises(Exception, match="displayed options"):
        asyncio.run(services.planning.resolve_conflict(session, "drop everything"))


def test_conflict_options_become_form_choices() -> None:
    from course_planner.agent.services import ConflictView

    view = conflict_view(
        ConflictView(
            summary="Too many credits.",
            options=(
                RelaxOption(kind="credit_range", credit_min=3, credit_max=16),
                RelaxOption(kind="add_semester", term="FA28"),
            ),
            unplaced=("CS 4780",),
        )
    )
    assert [o.choice for o in view.options] == ["relax:0", "relax:1", ""]
    assert view.options[-1].kind == "edit_skills"
    assert "CS 4780" in view.summary
    assert relax_label(RelaxOption(kind="move_fixed_course", courses=("CS 2110",))) == (
        "Unpin CS 2110"
    )


def test_session_removal_calls_hooks() -> None:
    store = SessionStore()
    ended: list[str] = []
    store.on_remove.append(ended.append)
    store.clear("abc")
    assert ended == ["abc"]


def test_production_factory_uses_fakes_only_when_asked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from course_planner.web import main

    monkeypatch.setenv(main.FAKE_SERVICES_ENV, "1")
    assert main.create_production_app().state.fake_service_mode is True

    monkeypatch.delenv(main.FAKE_SERVICES_ENV)
    monkeypatch.chdir(tmp_path)  # no data/index here
    with pytest.raises(RuntimeError, match="catalog index is missing"):
        main.create_production_app()
