"""ProfileService (C27): profile, courses, constraints, and the CR-1 checklist (Flow 3).

No LLM call. Profile values are checked by U3's `StudentProfile` validators.
"""

import re

from course_planner.agent.errors import StateError
from course_planner.agent.ports import CatalogReader, ChecklistPort
from course_planner.agent.services.models import (
    ChecklistItemView,
    ChecklistView,
    ConfirmedView,
    ConstraintsForm,
    ConstraintsView,
    CoursesView,
    ProfileForm,
    ProfileView,
    RecheckView,
    SessionState,
)
from course_planner.agent.tools import normalize_code
from course_planner.planner import (
    PlannerInputError,
    ProfileChange,
    StudentProfile,
    annotate_plan,
    apply_profile_change,
    fix_plan,
    validate_plan,
)
from course_planner.planner.validator import prereq_verdict

MAX_ENTRY_CHARS = 2000


def split_codes(text: str, catalog: CatalogReader) -> tuple[list[str], list[str]]:
    """Comma, semicolon, or newline separated codes -> (known codes, unknown entries)."""
    known: list[str] = []
    unknown: list[str] = []
    for part in re.split(r"[,;\n]", text[:MAX_ENTRY_CHARS]):
        if not part.strip():
            continue
        code = normalize_code(part)
        if code and catalog.has_course(code):
            if code not in known:
                known.append(code)
        else:
            unknown.append(part.strip()[:20])
    return known, unknown


def require_profile(s: SessionState) -> StudentProfile:
    if s.profile is None:
        raise StateError()
    return s.profile


class ProfileService:
    def __init__(
        self, catalog: CatalogReader, build_checklist: ChecklistPort, subjects: frozenset[str]
    ) -> None:
        self._catalog = catalog
        self._build_checklist = build_checklist
        self._subjects = subjects

    def update_profile(
        self, s: SessionState, form: ProfileForm
    ) -> tuple[SessionState, ProfileView]:
        data = s.profile.model_dump() if s.profile else {}
        profile = StudentProfile.model_validate(data | form.model_dump())
        return s.model_copy(update={"profile": profile}), ProfileView(profile=profile)

    def set_courses(
        self, s: SessionState, completed: str, in_progress: str
    ) -> tuple[SessionState, CoursesView]:
        profile = require_profile(s)
        done, unknown_done = split_codes(completed, self._catalog)
        now, unknown_now = split_codes(in_progress, self._catalog)
        now = [c for c in now if c not in done]
        profile = StudentProfile.model_validate(
            profile.model_dump()
            | {"completed": done, "in_progress": now, "unknown_codes": unknown_done + unknown_now}
        )
        view = CoursesView(
            completed=tuple(done),
            in_progress=tuple(now),
            unknown_codes=tuple(profile.unknown_codes),
        )
        return s.model_copy(update={"profile": profile}), view

    def set_constraints(
        self, s: SessionState, form: ConstraintsForm
    ) -> tuple[SessionState, ConstraintsView]:
        profile = require_profile(s)
        fixed = {}
        for code, term in form.fixed.items():
            clean = normalize_code(code)
            if clean is None or not self._catalog.has_course(clean):
                raise PlannerInputError(f"{code[:20]} is not in the loaded catalog.")
            fixed[clean] = term
        profile = StudentProfile.model_validate(
            profile.model_dump() | form.model_dump() | {"fixed": fixed}
        )
        return s.model_copy(update={"profile": profile}), ConstraintsView(profile=profile)

    def get_checklist(self, s: SessionState, code: str) -> ChecklistView:
        """CR-1 checklist for a course (U2 Checklist Builder through its port)."""
        profile = require_profile(s)
        clean = normalize_code(code)
        stored = self._catalog.get_rule(clean, "prerequisite") if clean else None
        if clean is None or stored is None:
            return ChecklistView(course=clean or code[:20], items=())
        checklist = self._build_checklist(
            stored, profile.taken(), profile.confirmed.clauses_for(clean), self._subjects
        )
        items = tuple(
            ChecklistItemView(
                item_id=i.item_id,
                kind=i.kind,
                label=i.label,
                satisfied=i.satisfied,
                outside_catalog=i.outside_catalog,
            )
            for i in checklist.items
        )
        return ChecklistView(course=clean, items=items)

    def confirm_prerequisites(
        self, s: SessionState, code: str, checked: list[str], unchecked: list[str]
    ) -> tuple[SessionState, RecheckView]:
        """Flow 3: apply ticks and unticks, re-check verdicts, keep placements (BR-SVC-4)."""
        profile = require_profile(s)
        clean = normalize_code(code)
        if clean is None:
            raise PlannerInputError(f"{code[:20]} is not a course code.")
        for field, items in (("confirm_items", checked), ("unconfirm_items", unchecked)):
            if items:
                change = ProfileChange(field=field, course=clean, items=tuple(items))
                profile = apply_profile_change(profile, change)

        plan, notes = s.plan, tuple[str, ...]()
        if plan is not None:
            violations = validate_plan(plan, profile, self._catalog)
            if violations:
                result = fix_plan(plan, violations, profile, self._catalog)
                if result.plan is None:
                    assert result.conflict is not None
                    # Keep the old profile and plan; tell the student why (FR-7.4).
                    view = RecheckView(verdicts={}, plan=s.plan, notes=(result.conflict.summary,))
                    return s, view
                plan = result.plan
                notes = tuple(f"{n.code}: {n.action}" for n in result.changes)

        if plan is not None:
            plan = annotate_plan(plan, profile, self._catalog)  # verdicts count earlier terms
        verdicts = {clean: prereq_verdict(clean, profile.taken(), profile, self._catalog)}
        new = s.model_copy(update={"profile": profile, "plan": plan})
        return new, RecheckView(verdicts=verdicts, plan=plan, notes=notes)

    def list_confirmed(self, s: SessionState) -> ConfirmedView:
        profile = require_profile(s)
        return ConfirmedView(
            codes=tuple(sorted(profile.confirmed.codes_from_checklist)),
            clauses={c: tuple(sorted(ids)) for c, ids in profile.confirmed.clauses.items()},
        )
