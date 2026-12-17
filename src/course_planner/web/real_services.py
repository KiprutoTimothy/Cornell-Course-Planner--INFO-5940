"""Real-service adapters: U5's web service Protocols on top of U4's services (C27).

U4's services take an immutable `SessionState` and return `(new_state, view)`. Each adapter here
reads the U4 state kept in the web session, calls U4, stores the new state only when the call
succeeds (BR-SVC-1), mirrors the values the templates read into the web session, and converts
U4's views to the web views. U4 and U3 errors become HTTP errors with their fixed public
messages (NFR-3.1), so no model output or stack trace reaches the page.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from fastapi import HTTPException
from pydantic import ValidationError

from course_planner.agent import AgentError, ModelOutputError, ModelUnavailableError
from course_planner.agent import services as u4
from course_planner.agent.models import Skill
from course_planner.catalog.codes import InvalidCourseCodeError, normalize_course_code
from course_planner.planner import (
    CatalogReader,
    OfferingStatus,
    Plan,
    PlannedCourse,
    PlannerInputError,
    RelaxOption,
)
from course_planner.web import models as web
from course_planner.web.session import SessionState

ADVISORY = (
    "Advisory only. This plan does not check graduation requirements "
    "and must be confirmed with an advisor."
)
ROSTER_PREFIX = "https://classes.cornell.edu/"
RELAX_PREFIX = "relax:"
FIXED_ENTRY = re.compile(r"^\s*([A-Za-z]{2,5}\s*\d{4})\s*[:\-]?\s*((?:SP|FA)\d{2})\s*$", re.I)
FIXED_FORMAT = "Enter fixed courses as a course code and a term, for example 'CS 4780: FA27'."
YES = frozenset({"yes", "y", "yes please", "confirm", "ok", "okay", "sure", "do it"})
NO = frozenset({"no", "n", "no thanks", "cancel", "don't", "do not"})
OFFERING_TEXT = {
    ("ok", "none"): "Offered in this kind of term in recent years",
    ("wrong_term", "none"): "Not usually offered in this kind of term",
    ("uncertain", "not_recent"): "Uncertain: not offered in recent years",
    ("uncertain", "no_history"): "Uncertain: no offering history in the loaded catalog",
}


# State and errors -----------------------------------------------------------------------------


def agent_state(session: SessionState) -> u4.SessionState:
    state = session.agent_state
    return state if isinstance(state, u4.SessionState) else u4.SessionState()


def commit(session: SessionState, state: u4.SessionState) -> None:
    """Store U4's new state and mirror what the templates read."""
    session.agent_state = state
    session.plan = state.plan
    profile = state.profile
    session.profile = profile
    if profile is not None:
        session.profile_data = profile.model_dump(
            include={
                "student_type",
                "program",
                "college",
                "year",
                "graduation_term",
                "credit_min",
                "credit_max",
            }
        )
        session.completed_courses = list(profile.completed)
        session.in_progress_courses = list(profile.in_progress)
        session.fixed_courses = [f"{code}: {term}" for code, term in profile.fixed.items()]
        session.unavailable_terms = sorted(profile.unavailable_terms)
        session.interests = split_values(profile.interests)
        session.avoid_topics = split_values(profile.avoid_topics)
        session.confirmed_courses = set(profile.confirmed.codes_from_checklist)
        session.confirmed_clauses = {c: set(ids) for c, ids in profile.confirmed.clauses.items()}
    if state.skill_map is not None:
        session.skills = state.skill_map.names()
        session.skill_source = source_label(state.skill_map.source)
        session.career_goal = state.skill_map.career
    elif state.goal is not None:
        session.career_goal = state.goal.goal


@contextmanager
def public_errors() -> Iterator[None]:
    """Turn U4 and U3 errors into HTTP errors that carry only their public message."""
    try:
        yield
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=exc.public_message) from exc
    except ModelOutputError as exc:
        raise HTTPException(status_code=502, detail=exc.public_message) from exc
    except AgentError as exc:
        raise HTTPException(status_code=422, detail=exc.public_message) from exc
    except PlannerInputError as exc:
        raise HTTPException(status_code=422, detail=exc.public_message) from exc
    except ValidationError as exc:
        message = "; ".join(str(e["msg"]).removeprefix("Value error, ") for e in exc.errors())
        raise HTTPException(status_code=422, detail=message[:500]) from exc


def canonical_codes(text: str) -> str:
    """Rewrite entries such as "cs1110" or "CS-1110" as "CS 1110" with U1's normalizer.

    U4's own normalizer only accepts the spaced form; unknown entries pass through unchanged so
    U4 still reports them to the student.
    """
    out = []
    for part in re.split(r"[,;\n]", text):
        try:
            out.append(normalize_course_code(part))
        except InvalidCourseCodeError:
            out.append(part.strip())
    return ", ".join(p for p in out if p)


def split_values(text: str) -> list[str]:
    return list(dict.fromkeys(v.strip() for v in text.replace("\n", ",").split(",") if v.strip()))


def source_label(source: str) -> Literal["reviewed", "ai-generated"]:
    return "reviewed" if source == "reviewed" else "ai-generated"


# View conversion --------------------------------------------------------------------------------


def offering_text(offering: OfferingStatus | None) -> str:
    if offering is None:
        return ""
    return OFFERING_TEXT.get((offering.status, offering.reason), offering.status.replace("_", " "))


def plan_course(course: PlannedCourse, catalog: CatalogReader) -> web.PlanCourse:
    info = catalog.get_course(course.code)
    url = info.roster_url if info is not None else ""
    return web.PlanCourse(
        code=course.code,
        title=(info.title if info is not None and info.title else course.code)[:200],
        credits=course.credits,
        skills=course.skills[:30],
        explanation=course.explanation[:1000],
        prerequisite_status=course.verdict.status.value if course.verdict else "Needs review",
        offering_status=offering_text(course.offering)[:100],
        roster_url=url if url.startswith(ROSTER_PREFIX) else None,
    )


def plan_view(plan: Plan, catalog: CatalogReader, message: str | None = None) -> web.PlanView:
    terms = {
        term: [plan_course(c, catalog) for c in plan.terms[term]]
        for term in plan.ordered_terms()[:8]
    }
    return web.PlanView(terms=terms, advisory=ADVISORY, message=message)


def relax_label(option: RelaxOption) -> str:
    courses = ", ".join(option.courses)
    if option.kind == "credit_range":
        label = f"Change credits per semester to {option.credit_min} to {option.credit_max}"
    elif option.kind == "number_of_courses":
        label = f"Plan fewer courses (leave out {courses})"
    elif option.kind == "add_semester":
        label = f"Add a semester ({option.term})" if option.term else "Add a semester"
    else:
        label = f"Unpin {courses}"
    return label if len(label) <= 100 else label[:97] + "..."


def conflict_view(view: u4.ConflictView) -> web.ConflictView:
    options = [
        web.ConflictOption(
            kind="relax_constraint", label=relax_label(o), choice=f"{RELAX_PREFIX}{i}"
        )
        for i, o in enumerate(view.options[:9])
    ]
    options.append(web.ConflictOption(kind="edit_skills", label="Edit your skills"))
    summary = view.summary
    if view.unplaced:
        summary += " Could not place: " + ", ".join(view.unplaced) + "."
    return web.ConflictView(summary=summary[:1000], options=options)


def goal_view(view: u4.GoalView) -> web.GoalView:
    if view.status == "follow_up":
        return web.GoalView(
            source="follow-up",
            question=" ".join(view.questions)[:500] or "Tell me more about the work you want.",
            suggested_careers=[c[:100] for c in view.suggested_careers[:6]],
        )
    assert view.skill_map is not None
    return mapped_view(view.skill_map.skills, view.skill_map.source)


def mapped_view(skills: tuple[Skill, ...], source: str) -> web.GoalView:
    return web.GoalView(
        skills=[s.name for s in skills][:30],
        source=source_label(source),
        covered_skills=[s.name for s in skills if s.covered][:30],
    )


# Adapters -----------------------------------------------------------------------------------


class RealProfileService:
    def __init__(self, service: u4.ProfileService) -> None:
        self._service = service

    def update_profile(self, session: SessionState, form: web.ProfileForm) -> web.ProfileView:
        with public_errors():
            new, _ = self._service.update_profile(
                agent_state(session), u4.ProfileForm(**form.model_dump())
            )
        commit(session, new)
        return web.ProfileView(profile=dict(session.profile_data), csrf_token=session.csrf_token)

    def set_courses(
        self, session: SessionState, completed: str, in_progress: str
    ) -> web.CoursesView:
        with public_errors():
            new, view = self._service.set_courses(
                agent_state(session), canonical_codes(completed), canonical_codes(in_progress)
            )
        commit(session, new)
        return web.CoursesView(
            completed=list(view.completed)[:50],
            in_progress=list(view.in_progress)[:50],
            unknown_codes=list(view.unknown_codes)[:50],
        )

    def get_checklist(self, session: SessionState, code: str) -> web.ChecklistView:
        state = agent_state(session)
        with public_errors():
            view = self._service.get_checklist(state, code)
        confirmed = self._confirmed_ids(state, view.course)
        items = [
            web.ChecklistItem(
                item_id=i.item_id[:120],
                kind=i.kind,
                label=i.label[:300],
                checked=i.satisfied or i.item_id in confirmed,
                outside_catalog=i.outside_catalog,
            )
            for i in view.items[:100]
        ]
        message = None if items else "This course has no prerequisites in the loaded catalog."
        return web.ChecklistView(code=view.course, items=items, message=message)

    def confirm_prerequisites(
        self, session: SessionState, code: str, checked: list[str], unchecked: list[str]
    ) -> web.RecheckView:
        state = agent_state(session)
        before = self._confirmed_ids(state, code)
        # Only items the student confirmed can be unconfirmed; completed courses stay completed.
        unchecked = [item for item in unchecked if item in before]
        checked = [item for item in checked if item not in before]
        with public_errors():
            new, view = self._service.confirm_prerequisites(state, code, checked, unchecked)
        if new is state and view.notes:
            # U4 kept the old profile because the plan no longer fits (FR-7.4).
            raise HTTPException(
                status_code=409,
                detail=f"Nothing was changed: {view.notes[0]}"[:500],
            )
        commit(session, new)
        after = self._confirmed_ids(new, code)
        return web.RecheckView(
            code=code,
            added=sorted(after - before)[:100],
            removed=sorted(before - after)[:100],
            changed=[code] if after != before else [],
        )

    def set_constraints(
        self, session: SessionState, form: web.ConstraintsForm
    ) -> web.ConstraintsView:
        fixed: dict[str, str] = {}
        for entry in split_values(form.fixed_courses):
            match = FIXED_ENTRY.match(entry)
            if match is None:
                raise HTTPException(status_code=422, detail=FIXED_FORMAT)
            fixed[canonical_codes(match.group(1))] = match.group(2).upper()
        with public_errors():
            u4_form = u4.ConstraintsForm(
                fixed=fixed,
                unavailable_terms=frozenset(
                    t.upper() for t in split_values(form.unavailable_terms)
                ),
                interests=form.interests,
                avoid_topics=form.avoid_topics,
            )
            new, _ = self._service.set_constraints(agent_state(session), u4_form)
        commit(session, new)
        return web.ConstraintsView(
            fixed_courses=session.fixed_courses[:50],
            unavailable_terms=session.unavailable_terms[:50],
            interests=session.interests[:50],
            avoid_topics=session.avoid_topics[:50],
        )

    def list_confirmed(self, session: SessionState) -> web.ConfirmedPrerequisitesView:
        state = agent_state(session)
        if state.profile is None:
            return web.ConfirmedPrerequisitesView()
        view = self._service.list_confirmed(state)
        return web.ConfirmedPrerequisitesView(
            courses=list(view.codes),
            clauses_by_course={c: list(ids) for c, ids in list(view.clauses.items())[:100]},
        )

    @staticmethod
    def _confirmed_ids(state: u4.SessionState, code: str) -> set[str]:
        if state.profile is None:
            return set()
        confirmed = state.profile.confirmed
        return set(confirmed.codes_from_checklist) | set(confirmed.clauses_for(code))


class RealCareerService:
    def __init__(self, service: u4.CareerService) -> None:
        self._service = service

    async def submit_goal(self, session: SessionState, goal: str) -> web.GoalView:
        """A goal, or an answer to the open follow-up question (refinement R7)."""
        state = agent_state(session)
        open_goal = state.goal if session.awaiting_career_followup else None
        suggested = open_goal.last.suggested_careers if open_goal and open_goal.last else ()
        if open_goal is not None and goal not in suggested:
            text, answers = open_goal.goal, (*open_goal.answers, goal)
        else:
            text, answers = goal, ()  # a new goal, or a suggested career picked from the list
        with public_errors():
            new, view = await self._service.submit_goal(state, text, answers)
        commit(session, new)
        session.awaiting_career_followup = view.status == "follow_up"
        return goal_view(view)

    def edit_skills(self, session: SessionState, form: web.SkillEditForm) -> web.GoalView:
        state = agent_state(session)
        reasons = {s.name: s.reason for s in state.skill_map.skills} if state.skill_map else {}
        names = [line.strip() for line in form.skills.splitlines() if line.strip()]
        with public_errors():
            u4_form = u4.SkillEditForm(
                skills=tuple(u4.SkillEdit(name=n, reason=reasons.get(n, "")) for n in names)
            )
            new, view = self._service.edit_skills(state, u4_form)
        commit(session, new)
        return mapped_view(view.skills, new.skill_map.source if new.skill_map else "ai_generated")

    async def compare(self, session: SessionState, careers: list[str]) -> web.ComparisonView:
        with public_errors():
            view = await self._service.compare(agent_state(session), careers)
        maps = view.comparison.maps
        return web.ComparisonView(
            careers=[
                web.CareerComparison(
                    career=m.career[:100] or "Career",
                    skills=m.names()[:30],
                    source=source_label(m.source),
                )
                for m in maps
            ],
            shared=list(view.comparison.shared)[:30],
        )


class RealPlanningService:
    def __init__(self, service: u4.PlanningService, catalog: CatalogReader) -> None:
        self._service = service
        self._catalog = catalog

    async def create_plan(self, session: SessionState) -> web.PlanView | web.ConflictView:
        with public_errors():
            new, view = await self._service.create_plan(agent_state(session))
        commit(session, new)
        return self._convert(view)

    async def resolve_conflict(
        self, session: SessionState, choice: str
    ) -> web.PlanView | web.ConflictView:
        if not choice.startswith(RELAX_PREFIX) or not choice[len(RELAX_PREFIX) :].isdigit():
            raise HTTPException(status_code=422, detail="Choose one of the displayed options.")
        with public_errors():
            relax = u4.RelaxChoice(option=int(choice[len(RELAX_PREFIX) :]))
            new, view = await self._service.resolve_conflict(agent_state(session), relax)
        commit(session, new)
        return self._convert(view)

    def _convert(self, view: u4.PlanView | u4.ConflictView) -> web.PlanView | web.ConflictView:
        if isinstance(view, u4.ConflictView):
            return conflict_view(view)
        notes = [f"{c.code}: {c.action.replace('_', ' ')}" for c in view.changes]
        if not view.avoid_applied:
            notes.append("Topics to avoid could not be checked for this plan.")
        message = "Adjusted to fit your constraints: " + "; ".join(notes) if notes else None
        return plan_view(view.plan, self._catalog, message)


class RealRevisionService:
    def __init__(self, service: u4.RevisionService, catalog: CatalogReader) -> None:
        self._service = service
        self._catalog = catalog

    def end_session(self, session_id: str) -> None:
        self._service.end_session(session_id)

    async def handle_message(
        self, session: SessionState, session_id: str, text: str
    ) -> web.RevisionView:
        state = agent_state(session)
        reply = " ".join(text.lower().strip(" .!").split())
        with public_errors():
            if state.pending_profile_change is not None and reply in YES | NO:
                new, view = self._service.confirm_profile_change(state, accept=reply in YES)
            else:
                state = state.model_copy(update={"pending_profile_change": None})
                new, view = await self._service.handle_message(state, session_id, text)
        commit(session, new)
        changed = list(view.notes) or (["Plan updated"] if view.changed else [])
        return web.RevisionView(
            answer=view.answer,
            plan=plan_view(view.plan, self._catalog) if view.plan is not None else None,
            changed=changed,
        )


class RealExportService:
    """Markdown export of the current session (FR-8). Built from the session; nothing stored."""

    def __init__(self, catalog: CatalogReader) -> None:
        self._catalog = catalog

    def export_markdown(self, session: SessionState) -> Iterator[str]:
        state = agent_state(session)
        yield "# Course Plan\n\n"
        yield "## Career goal\n\n"
        yield f"{session.career_goal or 'Not set'}\n\n"
        yield "## Skills\n\n"
        yield from (f"- {skill}\n" for skill in session.skills) if session.skills else ("None\n",)
        yield "\n## Plan\n\n"
        if state.plan is None:
            yield "No plan yet.\n"
        else:
            view = plan_view(state.plan, self._catalog)
            for term, courses in view.terms.items():
                yield f"### {term}\n\n"
                if not courses:
                    yield "No courses planned.\n\n"
                for c in courses:
                    yield f"- **{c.code}**: {c.title} ({c.credits} credits)\n"
                    yield f"  - Prerequisites: {c.prerequisite_status}\n"
                    if c.offering_status:
                        yield f"  - Offering: {c.offering_status}\n"
                    if c.skills:
                        yield f"  - Skills: {', '.join(c.skills)}\n"
                    if c.explanation:
                        yield f"  - Why: {c.explanation}\n"
                    if c.roster_url:
                        yield f"  - Class Roster: {c.roster_url}\n"
                yield "\n"
        yield "## Completed courses\n\n"
        yield from (f"- {code}\n" for code in session.completed_courses)
        yield "\n## In-progress courses\n\n"
        yield from (f"- {code}\n" for code in session.in_progress_courses)
        yield f"\n{ADVISORY}\n"


class RealHealthService:
    def __init__(self, service: u4.HealthService) -> None:
        self._service = service

    def shallow(self) -> dict[str, str]:
        return self._service.shallow()

    async def deep(self) -> web.HealthView:
        view = await self._service.deep()
        detail = {"model": view.model} | {
            name: "ok" if passed else "failed" for name, passed in view.checks.items()
        }
        return web.HealthView(status="ok" if view.ok else "degraded", detail=detail)

    def startup_check(self) -> None:
        self._service.startup_check()
