# ruff: noqa: B008

from collections.abc import AsyncIterator, Iterator
from typing import Protocol

from fastapi import Depends, HTTPException, Request, Response

from course_planner.web.fakes import (
    FakeCareerService,
    FakeExportService,
    FakeHealthService,
    FakePlanningService,
    FakeProfileService,
    FakeRevisionService,
)
from course_planner.web.models import (
    ChecklistView,
    ComparisonView,
    ConfirmedPrerequisitesView,
    ConflictView,
    ConstraintsForm,
    ConstraintsView,
    CoursesView,
    GoalView,
    HealthView,
    PlanView,
    ProfileForm,
    ProfileView,
    RecheckView,
    RevisionView,
    SkillEditForm,
)
from course_planner.web.session import (
    SessionState,
    SessionStore,
    acquire_session_lock,
)

session_store = SessionStore()


class ProfileService(Protocol):
    def update_profile(self, state: SessionState, form: ProfileForm) -> ProfileView: ...

    def set_courses(self, state: SessionState, completed: str, in_progress: str) -> CoursesView: ...

    def get_checklist(self, state: SessionState, code: str) -> ChecklistView: ...

    def set_constraints(self, state: SessionState, form: ConstraintsForm) -> ConstraintsView: ...

    def confirm_prerequisites(
        self, state: SessionState, code: str, checked: list[str], unchecked: list[str]
    ) -> RecheckView: ...

    def list_confirmed(self, state: SessionState) -> ConfirmedPrerequisitesView: ...


class CareerService(Protocol):
    async def submit_goal(self, state: SessionState, goal: str) -> GoalView: ...

    def edit_skills(self, state: SessionState, form: SkillEditForm) -> GoalView: ...

    async def compare(self, state: SessionState, careers: list[str]) -> ComparisonView: ...


class PlanningService(Protocol):
    async def create_plan(self, state: SessionState) -> PlanView | ConflictView: ...

    async def resolve_conflict(
        self, state: SessionState, choice: str
    ) -> PlanView | ConflictView: ...


class RevisionService(Protocol):
    async def handle_message(
        self, state: SessionState, session_id: str, text: str
    ) -> RevisionView: ...


class ExportService(Protocol):
    def export_markdown(self, state: SessionState) -> Iterator[str]: ...


class HealthService(Protocol):
    def shallow(self) -> dict[str, str]: ...

    async def deep(self) -> HealthView: ...

    def startup_check(self) -> None: ...


def get_session_store() -> SessionStore:
    return session_store


def get_session(request: Request, response: Response) -> SessionState:
    return session_store.get_or_create(request, response)


async def get_locked_session(
    session: SessionState = Depends(get_session),
) -> AsyncIterator[SessionState]:
    if not await acquire_session_lock(session):
        raise HTTPException(
            status_code=409, detail="Still working on your last request. Please wait."
        )  # DR-8
    try:
        yield session
    finally:
        session.lock.release()


def get_profile_service() -> ProfileService:
    return FakeProfileService()


def get_career_service() -> CareerService:
    return FakeCareerService()


def get_planning_service() -> PlanningService:
    return FakePlanningService()


def get_revision_service() -> RevisionService:
    return FakeRevisionService()


def get_health_service() -> HealthService:
    return FakeHealthService()


def get_export_service() -> ExportService:
    return FakeExportService()
