import pytest
from fastapi.testclient import TestClient

from course_planner.web.app import create_app
from course_planner.web.dependencies import get_health_service, get_planning_service
from course_planner.web.models import ConflictOption, ConflictView, HealthView, PlanView
from course_planner.web.session import SessionState


def test_index_sets_security_headers_and_session_cookie() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "Cornell Course Planner" in response.text
    assert "course_planner_session=" in response.headers["set-cookie"]
    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "unsafe-inline" not in response.headers["content-security-policy"]


def test_health_routes() -> None:
    with TestClient(create_app()) as client:
        shallow = client.get("/health")
        deep = client.get("/health/deep")

    assert shallow.status_code == 200
    assert shallow.json() == {"status": "ok"}
    assert deep.status_code == 503
    assert deep.json()["status"] == "not_configured"
    assert set(deep.json()["detail"].values()) == {"not_configured"}


def test_deep_health_uses_injected_service() -> None:
    class ReadyHealthService:
        async def deep(self) -> HealthView:
            return HealthView(status="ok", detail={"ollama": "available"})

    with TestClient(create_app({get_health_service: lambda: ReadyHealthService()})) as client:
        response = client.get("/health/deep")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "detail": {"ollama": "available"}}


def test_static_htmx_is_served() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/static/vendor/htmx.min.js")

    assert response.status_code == 200
    assert "htmx" in response.text.lower()


def extract_csrf(html: str) -> str:
    marker = 'name="csrf_token" value="'
    start = html.find(marker)
    if start == -1:
        raise AssertionError("CSRF token not found")
    start += len(marker)
    return html[start : html.find('"', start)]


def test_profile_and_course_routes() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        csrf = extract_csrf(profile.text)
        saved = client.post(
            "/profile",
            data={
                "student_type": "undergraduate",
                "program": "Information Science",
                "college": "Cornell",
                "year": "Junior",
                "graduation_term": "SP27",
                "credit_min": "12",
                "credit_max": "18",
                "csrf_token": csrf,
            },
        )
        courses = client.post(
            "/profile/courses",
            data={
                "completed": "cs1110, CS 2110",
                "in_progress": "INFO 2950",
                "csrf_token": csrf,
            },
        )

    assert profile.status_code == 200
    assert 'id="credit-min" name="credit_min"' in profile.text
    assert 'id="credit-max" name="credit_max"' in profile.text
    assert 'name="credit_min" type="number" min="1" max="30" value="" required' in profile.text
    assert 'name="credit_max" type="number" min="1" max="30" value="" required' in profile.text
    assert saved.status_code == 200
    assert "Profile saved" in saved.text
    assert courses.status_code == 200
    assert "CS 1110" in courses.text
    assert "INFO 2950" in courses.text


def test_profile_rejects_invalid_credit_range() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        csrf = extract_csrf(profile.text)
        response = client.post(
            "/profile",
            data={
                "student_type": "undergraduate",
                "program": "Information Science",
                "college": "Cornell",
                "year": "Junior",
                "graduation_term": "SP27",
                "credit_min": "20",
                "credit_max": "18",
                "csrf_token": csrf,
            },
        )

    assert response.status_code == 422
    assert "credit_min" in response.text or "credit" in response.text.lower()


def test_missing_credit_value_preserves_other_profile_inputs() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        csrf = extract_csrf(profile.text)
        response = client.post(
            "/profile",
            data={
                "student_type": "undergraduate",
                "program": "Information Science",
                "college": "Cornell",
                "year": "Junior",
                "graduation_term": "SP27",
                "credit_min": "",
                "credit_max": "18",
                "csrf_token": csrf,
            },
        )

    assert response.status_code == 422
    assert 'name="program" value="Information Science"' in response.text
    assert 'name="credit_min" type="number" min="1" max="30" value="" required' in response.text
    assert "credit_min" in response.text or "credit" in response.text.lower()


def test_constraints_reject_values_over_model_limit() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        csrf = extract_csrf(profile.text)
        response = client.post(
            "/profile/constraints",
            data={"interests": "x" * 501, "csrf_token": csrf},
        )

    assert response.status_code == 422
    assert "string should have at most 500 characters" in response.text.lower()


def test_career_checklist_plan_and_chat_routes() -> None:
    with TestClient(create_app()) as client:
        career = client.get("/career")
        career_csrf = extract_csrf(career.text)
        skills = client.post(
            "/career/goal",
            data={"goal": "data scientist", "csrf_token": career_csrf},
        )

        profile = client.get("/profile")
        profile_csrf = extract_csrf(profile.text)
        checklist = client.get("/prerequisites/CS 4780")
        confirmed = client.post(
            "/prerequisites/CS 4780/confirm",
            data={"checked": ["course:CS 2110"], "csrf_token": profile_csrf},
        )

        plan_page = client.get("/plan")
        plan_csrf = extract_csrf(plan_page.text)
        plan = client.post("/plan", data={"csrf_token": plan_csrf})

        chat_page = client.get("/chat")
        chat_csrf = extract_csrf(chat_page.text)
        chat = client.post(
            "/chat",
            data={"message": "Move a course", "csrf_token": chat_csrf},
        )

    assert skills.status_code == 200
    assert "data analysis" in skills.text
    assert checklist.status_code == 200
    assert "Confirm prerequisites" in checklist.text
    assert confirmed.status_code == 200
    assert "Prerequisite confirmations updated" in confirmed.text
    assert plan.status_code == 200
    assert "Advisory" in plan.text
    assert chat.status_code == 200
    assert "no plan was changed" in chat.text


def test_career_follow_up_skills_comparison_and_persistence() -> None:
    with TestClient(create_app()) as client:
        page = client.get("/career")
        csrf = extract_csrf(page.text)
        follow_up = client.post(
            "/career/goal",
            data={"goal": "I like helping people", "csrf_token": csrf},
        )
        suggestions = client.post(
            "/career/follow-up",
            data={"answer": "healthcare data science", "csrf_token": csrf},
        )
        mapped = client.post(
            "/career/select",
            data={"goal": "Data scientist", "csrf_token": csrf},
        )
        edited = client.post(
            "/career/skills",
            data={"skills": "interviewing\nsurvey methods", "csrf_token": csrf},
        )
        refreshed = client.get("/career")
        comparison = client.post(
            "/career/compare",
            data={
                "careers": "Data scientist\nSoftware engineer",
                "csrf_token": csrf,
            },
        )
        unsafe_label = client.post(
            "/career/compare",
            data={"careers": "<script>\nSoftware engineer", "csrf_token": csrf},
        )

    assert follow_up.status_code == 200
    assert "Which kind of work" in follow_up.text
    assert suggestions.status_code == 200
    assert "Data scientist" in suggestions.text
    assert mapped.status_code == 200
    assert "data analysis" in mapped.text
    assert edited.status_code == 200
    assert "interviewing" in refreshed.text
    assert comparison.status_code == 200
    assert "Shared skills" in comparison.text
    assert unsafe_label.status_code == 200
    assert "<script>" not in unsafe_label.text
    assert "&lt;script&gt;" in unsafe_label.text


def test_constraints_persist_and_confirmed_prerequisites_are_reviewable() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        csrf = extract_csrf(profile.text)
        constraints = client.post(
            "/profile/constraints",
            data={
                "fixed_courses": "CS 2110, INFO 2950",
                "unavailable_terms": "FA27",
                "interests": "data science",
                "avoid_topics": "deep learning",
                "csrf_token": csrf,
            },
        )
        persisted_profile = client.get("/profile")
        checklist = client.get("/prerequisites/CS 4780")
        confirmed = client.post(
            "/prerequisites/CS 4780/confirm",
            data={"checked": ["course:CS 2110"], "csrf_token": csrf},
        )
        confirmed_list = client.get("/prerequisites/confirmed")

    assert constraints.status_code == 200
    assert "CS 2110" in persisted_profile.text
    assert "data science" in persisted_profile.text
    assert "checklist" in checklist.text
    assert confirmed.status_code == 200
    assert "CS 2110" in confirmed_list.text


def test_real_service_mode_requires_all_service_providers() -> None:
    with (
        pytest.raises(RuntimeError, match="requires explicit providers"),
        TestClient(create_app(fake_service_mode=False)),
    ):
        pass


def test_plan_conflict_choices_are_session_bound_and_validated() -> None:
    class ChoiceService:
        def __init__(self) -> None:
            self.resolve_calls: list[str] = []

        async def create_plan(self, state: SessionState) -> ConflictView:
            del state
            return ConflictView(
                summary="Choose a constraint to relax.",
                options=[
                    ConflictOption(
                        kind="relax_constraint",
                        label="Relax credit limit",
                        choice="relax-credit-limit",
                    )
                ],
            )

        async def resolve_conflict(self, state: SessionState, choice: str) -> PlanView:
            del state
            self.resolve_calls.append(choice)
            return PlanView(terms={}, advisory="Advisory only.")

    service = ChoiceService()
    with TestClient(create_app({get_planning_service: lambda: service})) as client:
        page = client.get("/plan")
        csrf = extract_csrf(page.text)
        conflict = client.post("/plan", data={"csrf_token": csrf})
        invalid = client.post(
            "/plan/resolve",
            data={"choice": "not-displayed", "csrf_token": csrf},
        )
        resolved = client.post(
            "/plan/resolve",
            data={"choice": "relax-credit-limit", "csrf_token": csrf},
        )

    assert 'value="relax-credit-limit"' in conflict.text
    assert invalid.status_code == 422
    assert "Choose one of the displayed options" in invalid.text
    assert resolved.status_code == 200
    assert "Advisory only." in resolved.text
    assert service.resolve_calls == ["relax-credit-limit"]


def test_body_limit_and_chat_rate_limit() -> None:
    with TestClient(create_app()) as client:
        oversized = client.post(
            "/chat",
            content=b"x",
            headers={"content-length": "65537"},
        )
        page = client.get("/chat")
        csrf = extract_csrf(page.text)
        chat_responses = [
            client.post(
                "/chat",
                data={"message": "Test message", "csrf_token": csrf},
            )
            for _ in range(11)
        ]

    assert oversized.status_code == 413
    assert all(response.status_code == 200 for response in chat_responses[:10])
    assert chat_responses[-1].status_code == 429


def test_session_cookie_is_secure_over_https() -> None:
    with TestClient(create_app(), base_url="https://testserver") as client:
        response = client.get("/")

    assert "Secure" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]


def test_request_logs_omit_student_content(caplog: pytest.LogCaptureFixture) -> None:
    secret_text = "private-career-goal-7d4ca9"
    with TestClient(create_app()) as client:
        page = client.get("/chat")
        csrf = extract_csrf(page.text)
        client.post(
            "/chat",
            data={"message": secret_text, "csrf_token": csrf},
        )

    logs = caplog.text
    assert secret_text not in logs
    assert '"request_id"' in logs
    assert '"event":"http_request"' in logs


def test_csrf_rejection() -> None:
    with TestClient(create_app()) as client:
        client.get("/profile")
        response = client.post(
            "/career/goal",
            data={"goal": "data scientist", "csrf_token": "wrong"},
        )

    assert response.status_code == 403


def test_visible_labels_and_accessible_status_regions() -> None:
    with TestClient(create_app()) as client:
        profile = client.get("/profile")
        career = client.get("/career")
        plan = client.get("/plan")
        chat = client.get("/chat")

    assert 'for="student-type"' in profile.text
    assert 'for="completed"' in profile.text
    assert 'aria-live="polite"' in profile.text
    assert 'for="career-goal"' in career.text
    assert 'aria-live="polite"' in career.text
    assert "advisory" in plan.text.lower()
    assert 'for="chat-message"' in chat.text
    assert 'aria-live="polite"' in chat.text
