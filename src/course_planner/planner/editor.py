"""C20 Plan Editor: apply a structured change to a copy of the plan or profile (B4:A).

Algorithm: business-logic-model.md section 6. Rules: BR-EDT-1 to BR-EDT-8, BR-PIN-5.
Courses a change does not name keep their term and credits (FR-7.4). The result is not
validated here; the caller runs the validator and, if needed, the Fixer with `protected`.
"""

import re
from typing import Any

from pydantic import ValidationError

from course_planner.planner import errors
from course_planner.planner.models import (
    COURSE_CODE_PATTERN,
    ConfirmedPrerequisites,
    EditResult,
    Plan,
    PlanChange,
    PlannedCourse,
    ProfileChange,
    StudentProfile,
    plan_terms,
)
from course_planner.planner.ports import CatalogReader

_CODE = re.compile(COURSE_CODE_PATTERN)


def _copy_terms(plan: Plan) -> dict[str, list[PlannedCourse]]:
    return {term: list(courses) for term, courses in plan.terms.items()}


def _new_course(code: str, catalog: CatalogReader) -> PlannedCourse:
    info = catalog.get_course(code)
    if info is None:
        raise errors.course_not_in_catalog(code)
    # BR-CRD-5: start at the catalog minimum; the student can raise it (F4:B).
    return PlannedCourse(
        code=code,
        credits=info.credits_min,
        credits_min=info.credits_min,
        credits_max=info.credits_max,
    )


def _check_new(code: str, plan: Plan, profile: StudentProfile, catalog: CatalogReader) -> None:
    if not catalog.has_course(code):  # BR-EDT-3
        raise errors.course_not_in_catalog(code)
    if plan.locate(code) is not None:
        raise errors.course_already_planned(code)
    if code in profile.taken():
        raise errors.course_already_taken(code)


def _check_term(term: str, profile: StudentProfile) -> None:
    allowed = plan_terms(profile.graduation_term)
    if term not in allowed:
        raise errors.term_outside_horizon(term, allowed)


def _require(value: str | None, action: str) -> str:
    if value is None:
        raise errors.change_incomplete(action)
    return value


def apply_plan_change(
    plan: Plan, change: PlanChange, profile: StudentProfile, catalog: CatalogReader
) -> EditResult:
    """Apply `change` to a copy of `plan` (and of `profile` for pins and blocked terms)."""
    terms = _copy_terms(plan)
    fixed = dict(profile.fixed)
    blocked = set(profile.unavailable_terms)
    action = change.action
    changed: list[str] = []
    protected: frozenset[str] = frozenset()

    if action == "swap":
        old, new = _require(change.old_code, action), _require(change.new_code, action)
        found = plan.locate(old)
        if found is None:
            raise errors.course_not_in_plan(old)
        _check_new(new, plan, profile, catalog)
        term, _ = found
        terms[term] = [_new_course(new, catalog) if c.code == old else c for c in terms[term]]
        fixed.pop(old, None)  # the student replaced it explicitly (BR-PIN-5)
        changed.append(f"swapped {old} for {new} in {term}")
        protected = frozenset({new})

    elif action == "move":
        code, target = _require(change.code, action), _require(change.term, action)
        found = plan.locate(code)
        if found is None:
            raise errors.course_not_in_plan(code)
        _check_term(target, profile)
        source, course = found
        if source != target:
            terms[source] = [c for c in terms[source] if c is not course]
            terms.setdefault(target, []).append(course)
        if code in fixed:
            fixed[code] = target  # BR-EDT-6
        changed.append(f"moved {code} from {source} to {target}")
        protected = frozenset({code})

    elif action == "add":
        code, target = _require(change.code, action), _require(change.term, action)
        _check_new(code, plan, profile, catalog)
        _check_term(target, profile)
        terms.setdefault(target, []).append(_new_course(code, catalog))
        changed.append(f"added {code} to {target}")
        protected = frozenset({code})

    elif action == "remove":
        code = _require(change.code, action)
        found = plan.locate(code)
        if found is None:
            raise errors.course_not_in_plan(code)
        source, course = found
        terms[source] = [c for c in terms[source] if c is not course]
        fixed.pop(code, None)  # BR-EDT-6
        changed.append(f"removed {code} from {source}")

    elif action == "set_credits":
        code = _require(change.code, action)
        credits = change.credits if change.credits is not None else -1
        found = plan.locate(code)
        if found is None:
            raise errors.course_not_in_plan(code)
        source, course = found
        info = catalog.get_course(code)
        if info is None:
            raise errors.course_not_in_catalog(code)
        if not info.credits_min <= credits <= info.credits_max:  # BR-CRD-6
            raise errors.credits_out_of_range(code, credits, info.credits_min, info.credits_max)
        terms[source] = [
            c.model_copy(update={"credits": credits}) if c is course else c for c in terms[source]
        ]
        changed.append(f"set {code} to {credits} credits")
        protected = frozenset({code})

    else:  # block_term
        target = _require(change.term, action)
        _check_term(target, profile)
        blocked.add(target)  # BR-EDT-5: its courses stay for the validator to flag
        changed.append(f"blocked {target}")

    new_profile = profile.model_copy(
        update={"fixed": fixed, "unavailable_terms": frozenset(blocked)}
    )
    if (
        new_profile.fixed != profile.fixed
        or new_profile.unavailable_terms != profile.unavailable_terms
    ):
        new_profile = _revalidate(new_profile.model_dump(), "fixed")
    return EditResult(
        plan=Plan(terms=terms), profile=new_profile, changed=tuple(changed), protected=protected
    )


def _revalidate(data: dict[str, Any], field: str) -> StudentProfile:
    try:
        return StudentProfile.model_validate(data)
    except ValidationError as exc:
        raise errors.invalid_profile_value(field) from exc


def apply_profile_change(profile: StudentProfile, change: ProfileChange) -> StudentProfile:
    """Return a new profile with `change` applied, checked with the entry limits (BR-EDT-7, 8)."""
    if change.field in ("confirm_items", "unconfirm_items"):
        course = change.course
        if course is None:
            raise errors.change_incomplete(change.field)
        codes = {item for item in change.items if _CODE.match(item)}
        clauses = {item for item in change.items if not _CODE.match(item)}
        from_checklist = set(profile.confirmed.codes_from_checklist)
        by_course = {c: set(ids) for c, ids in profile.confirmed.clauses.items()}
        if change.field == "confirm_items":
            from_checklist |= codes  # FR-1.9.3: counts everywhere
            if clauses:
                by_course.setdefault(course, set()).update(clauses)  # FR-1.9.4: this course only
        else:
            from_checklist -= codes
            if course in by_course:
                by_course[course] -= clauses
        confirmed = ConfirmedPrerequisites(
            clauses={c: frozenset(ids) for c, ids in by_course.items() if ids},
            codes_from_checklist=frozenset(from_checklist),
        )
        return profile.model_copy(update={"confirmed": confirmed})

    data = profile.model_dump()
    data[change.field] = change.value
    return _revalidate(data, change.field)
