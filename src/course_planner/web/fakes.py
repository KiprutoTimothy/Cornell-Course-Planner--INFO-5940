from collections.abc import Iterator

from course_planner.catalog.codes import InvalidCourseCodeError, normalize_course_code
from course_planner.web.models import (
    CareerComparison,
    ChecklistItem,
    ChecklistView,
    ComparisonView,
    ConfirmedPrerequisitesView,
    ConflictOption,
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
from course_planner.web.session import SessionState

CAREER_SKILL_FIXTURES = {
    "software engineer": [
        "programming",
        "data structures",
        "software design",
        "algorithms",
        "systems",
        "collaboration",
    ],
    "data scientist": [
        "statistics",
        "programming",
        "data analysis",
        "data visualization",
        "machine learning",
        "communication",
    ],
    "ml engineer": [
        "programming",
        "linear algebra",
        "statistics",
        "machine learning",
        "data engineering",
        "systems",
    ],
    "product manager": [
        "product strategy",
        "user research",
        "data analysis",
        "communication",
        "experimentation",
        "project planning",
    ],
    "ux designer": [
        "user research",
        "interaction design",
        "prototyping",
        "accessibility",
        "visual communication",
        "usability testing",
    ],
    "quantitative analyst": [
        "probability",
        "statistics",
        "linear algebra",
        "programming",
        "optimization",
        "financial modeling",
    ],
}


class FakeProfileService:
    def update_profile(self, state: SessionState, form: ProfileForm) -> ProfileView:
        state.profile_data = form.model_dump()
        return ProfileView(profile=state.profile_data, csrf_token=state.csrf_token)

    def set_courses(self, state: SessionState, completed: str, in_progress: str) -> CoursesView:
        completed_codes: list[str] = []
        in_progress_codes: list[str] = []
        unknown_codes: list[str] = []

        for raw_list, target in (
            (completed, completed_codes),
            (in_progress, in_progress_codes),
        ):
            for item in raw_list.split(","):
                item = item.strip()
                if not item:
                    continue
                try:
                    target.append(normalize_course_code(item))
                except InvalidCourseCodeError:
                    unknown_codes.append(item)

        state.completed_courses = list(dict.fromkeys(completed_codes))
        state.in_progress_courses = list(dict.fromkeys(in_progress_codes))
        return CoursesView(
            completed=state.completed_courses,
            in_progress=state.in_progress_courses,
            unknown_codes=unknown_codes,
        )

    def get_checklist(self, state: SessionState, code: str) -> ChecklistView:
        items = (
            [
                ChecklistItem(
                    item_id="course:CS 2110",
                    kind="course",
                    label="CS 2110 (development fixture item)",
                    checked="CS 2110" in state.confirmed_courses,
                )
            ]
            if code == "CS 4780"
            else []
        )
        return ChecklistView(
            code=code,
            items=items,
            message=(
                None
                if items
                else (
                    "No prerequisite fixture exists for this course; "
                    "the real U4 service is not connected."
                )
            ),
        )

    def set_constraints(self, state: SessionState, form: ConstraintsForm) -> ConstraintsView:
        state.fixed_courses = _split_values(form.fixed_courses)
        state.unavailable_terms = _split_values(form.unavailable_terms)
        state.interests = _split_values(form.interests)
        state.avoid_topics = _split_values(form.avoid_topics)
        return ConstraintsView(
            fixed_courses=state.fixed_courses,
            unavailable_terms=state.unavailable_terms,
            interests=state.interests,
            avoid_topics=state.avoid_topics,
        )

    def confirm_prerequisites(
        self, state: SessionState, code: str, checked: list[str], unchecked: list[str]
    ) -> RecheckView:
        valid_items = {item.item_id for item in self.get_checklist(state, code).items}
        requested = {*checked, *unchecked}
        if not requested.issubset(valid_items):
            raise ValueError("The checklist contains an item that is not available")
        before = set(state.confirmed_courses)
        for item_id in checked:
            if item_id.startswith("course:"):
                course = item_id.removeprefix("course:")
                state.confirmed_courses.add(course)
                state.completed_courses = list(dict.fromkeys([*state.completed_courses, course]))
        for item_id in unchecked:
            if item_id.startswith("course:"):
                course = item_id.removeprefix("course:")
                state.confirmed_courses.discard(course)
                state.completed_courses = [
                    item for item in state.completed_courses if item != course
                ]
        return RecheckView(
            code=code,
            added=sorted(state.confirmed_courses - before),
            removed=sorted(before - state.confirmed_courses),
            changed=[code],
        )

    def list_confirmed(self, state: SessionState) -> ConfirmedPrerequisitesView:
        return ConfirmedPrerequisitesView(
            courses=sorted(state.confirmed_courses),
            clauses_by_course={
                code: sorted(clauses) for code, clauses in state.confirmed_clauses.items()
            },
        )


class FakeCareerService:
    async def submit_goal(self, state: SessionState, goal: str) -> GoalView:
        if state.awaiting_career_followup:
            state.awaiting_career_followup = False
            state.career_goal = f"{state.career_goal}; {goal.strip()}"
            return GoalView(
                source="fixture",
                suggested_careers=[
                    "Data scientist",
                    "Software engineer",
                    "UX designer",
                ],
            )
        if _is_vague_goal(goal):
            state.career_goal = goal.strip()
            state.awaiting_career_followup = True
            return GoalView(
                skills=[],
                source="follow-up",
                question="Which kind of work would you like to explore first?",
            )
        return self._mapping(state, goal)

    def edit_skills(self, state: SessionState, form: SkillEditForm) -> GoalView:
        state.skills = [item.strip() for item in form.skills.splitlines() if item.strip()]
        return GoalView(skills=state.skills, source="fixture")

    async def compare(self, state: SessionState, careers: list[str]) -> ComparisonView:
        comparisons: list[CareerComparison] = []
        for career in careers:
            mapping = _fixture_skills_for(career)
            comparisons.append(CareerComparison(career=career, skills=mapping, source="fixture"))
        shared = (
            sorted(set.intersection(*(set(item.skills) for item in comparisons)))
            if comparisons
            else []
        )
        return ComparisonView(careers=comparisons, shared=shared)

    def _mapping(self, state: SessionState, goal: str) -> GoalView:
        state.career_goal = goal.strip()
        skills = _fixture_skills_for(goal)
        state.skills = skills
        state.skill_source = "fixture"
        return GoalView(skills=skills, source="fixture")


class FakePlanningService:
    async def create_plan(self, state: SessionState) -> PlanView | ConflictView:
        if not state.skills:
            return ConflictView(
                summary="Add a career goal and at least one skill before requesting a plan.",
                options=[ConflictOption(kind="edit_skills", label="Add or edit skills")],
            )
        return PlanView(
            terms={},
            advisory="Advisory only. This plan does not check graduation requirements.",
            message="No real plan can be built until the U4 planning service is connected.",
        )

    async def resolve_conflict(self, state: SessionState, choice: str) -> PlanView | ConflictView:
        if choice != "edit_skills":
            raise ValueError("Choose one of the displayed options")
        return await self.create_plan(state)


class FakeRevisionService:
    async def handle_message(self, state: SessionState, session_id: str, text: str) -> RevisionView:
        del session_id, text
        return RevisionView(
            answer="Development fixture only: the U4 revision service is not connected, "
            "so no plan was changed."
        )


class FakeExportService:
    def export_markdown(self, state: SessionState) -> Iterator[str]:
        yield "# Course Plan\n\n"
        yield "Development fixture export; not a generated plan.\n\n"
        yield "## Career goal\n\n"
        yield f"{state.career_goal or 'Not set'}\n\n"
        yield "## Skills\n\n"
        yield from (f"- {skill}\n" for skill in state.skills)
        yield "\n## Completed courses\n\n"
        yield from (f"- {course}\n" for course in state.completed_courses)
        yield "\n## In-progress courses\n\n"
        yield from (f"- {course}\n" for course in state.in_progress_courses)
        yield (
            "\nAdvisory only. This plan does not check graduation requirements "
            "and must be confirmed with an advisor.\n"
        )


class FakeHealthService:
    def shallow(self) -> dict[str, str]:
        return {"status": "ok"}

    async def deep(self) -> HealthView:
        return HealthView(
            status="not_configured",
            detail={
                "ollama": "not_configured",
                "sqlite": "not_configured",
                "chroma": "not_configured",
                "embedding_model": "not_configured",
            },
        )

    def startup_check(self) -> None:
        raise RuntimeError("U4 health checks are not configured")


def _split_values(value: str) -> list[str]:
    return list(
        dict.fromkeys(item.strip() for item in value.replace("\n", ",").split(",") if item.strip())
    )


def _is_vague_goal(goal: str) -> bool:
    normalized = goal.casefold()
    return any(
        phrase in normalized for phrase in ("don't know", "do not know", "not sure", "i like")
    )


def _fixture_skills_for(career: str) -> list[str]:
    normalized = career.casefold().strip()
    for label, skills in CAREER_SKILL_FIXTURES.items():
        if label in normalized:
            return list(skills)
    return [
        "research",
        "data analysis",
        "communication",
        "problem solving",
        "programming",
        "domain knowledge",
    ]
