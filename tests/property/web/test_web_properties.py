"""Properties for U5 web form transformations and session state."""

import string

from hypothesis import given
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
from starlette.requests import Request
from starlette.responses import Response

from course_planner.web.fakes import FakeProfileService
from course_planner.web.models import SkillEditForm
from course_planner.web.session import SessionState, SessionStore


def _request(cookie: str | None = None) -> Request:
    headers = [(b"host", b"testserver")]
    if cookie:
        headers.append((b"cookie", f"course_planner_session={cookie}".encode()))
    return Request({"type": "http", "headers": headers, "method": "GET", "path": "/"})


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["CS", "cs", "INFO", "info", "MATH", "math"]),
            st.integers(min_value=1000, max_value=9999),
        ),
        min_size=0,
        max_size=30,
    )
)
def test_course_input_normalization_is_unique_and_idempotent(
    generated_courses: list[tuple[str, int]],
) -> None:
    raw_courses = ", ".join(f"{subject} {number:04d}" for subject, number in generated_courses)
    service = FakeProfileService()
    state = SessionState(session_id="test", csrf_token="token")

    first = service.set_courses(state, raw_courses, "")
    second = service.set_courses(state, raw_courses, "")

    expected = list(
        dict.fromkeys(f"{subject.upper()} {number:04d}" for subject, number in generated_courses)
    )
    assert first.completed == expected
    assert second.completed == first.completed
    assert len(first.completed) == len(set(first.completed))


@given(
    st.lists(
        st.text(
            alphabet=string.ascii_letters + " -",
            min_size=1,
            max_size=100,
        ).filter(str.strip),
        unique_by=str.casefold,
        max_size=30,
    )
)
def test_skill_list_parse_format_round_trip(skills: list[str]) -> None:
    form = SkillEditForm(skills="\n".join(skills), csrf_token="token")
    reparsed = SkillEditForm(skills=form.skills, csrf_token="token")

    assert reparsed.skills == form.skills


class SessionStoreStateMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.store = SessionStore(max_sessions=5)
        self.issued_ids: list[str] = []

    @rule()
    def create_session(self) -> None:
        state = self.store.get_or_create(_request(), Response())
        assert state.session_id not in self.issued_ids
        assert state.csrf_token
        self.issued_ids.append(state.session_id)

    @rule(index=st.integers(min_value=0, max_value=50))
    def reuse_or_reissue_session(self, index: int) -> None:
        if index >= len(self.issued_ids):
            return
        session_id = self.issued_ids[index]
        existing = self.store._sessions.get(session_id)
        state = self.store.get_or_create(_request(session_id), Response())
        if existing is None:
            assert state.session_id != session_id
            self.issued_ids.append(state.session_id)
        else:
            assert state is existing

    @invariant()
    def store_respects_capacity_and_token_uniqueness(self) -> None:
        active = list(self.store._sessions.values())
        assert len(active) <= 5
        assert len({state.csrf_token for state in active}) == len(active)


TestSessionStoreStateMachine = SessionStoreStateMachine.TestCase
