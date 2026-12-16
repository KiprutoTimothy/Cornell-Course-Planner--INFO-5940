"""C17 Plan Validator: the single gate every plan passes before display (FR-6.5, FR-6.7).

Algorithm: business-logic-model.md section 3. Rules: BR-VAL, BR-PRQ, BR-PIN, BR-CRD, BR-OFF,
BR-OVL. Pure and deterministic (BR-VAL-3); details use fixed templates (BR-VAL-4).
"""

from dataclasses import dataclass

from course_planner.planner.models import (
    OfferingStatus,
    Plan,
    PlannedCourse,
    StudentProfile,
    Violation,
    ViolationKind,
    term_key,
)
from course_planner.planner.ports import CatalogReader
from course_planner.planner.terms import offering_status, placeable_terms, plan_terms, term_credits
from course_planner.prereq import AllOf, AnyOf, CourseReq, Rule, Status, Verdict, evaluate

K = ViolationKind


def rule_codes(rule: Rule | None) -> frozenset[str]:
    """Every course code a rule names."""
    if rule is None:
        return frozenset()
    if isinstance(rule, CourseReq):
        return frozenset({rule.code})
    if isinstance(rule, AllOf | AnyOf):
        return frozenset().union(*(rule_codes(item) for item in rule.items))
    return frozenset()


def prereq_verdict(
    code: str, taken_before: frozenset[str], profile: StudentProfile, catalog: CatalogReader
) -> Verdict:
    """Prerequisite verdict for `code` against courses taken plus earlier terms (BR-PRQ-1)."""
    stored = catalog.get_rule(code, "prerequisite")
    if stored is None:  # BR-PRQ-6
        return Verdict(status=Status.MET, original_text="")
    return evaluate(
        stored.rule,
        taken_before,
        stored.original_text,
        verified=stored.verified,
        confirmed_clauses=profile.confirmed.clauses_for(code),
    )


def coreq_verdict(
    code: str, taken_through: frozenset[str], profile: StudentProfile, catalog: CatalogReader
) -> Verdict | None:
    """Corequisite verdict against courses taken plus this and earlier terms (BR-PRQ-5)."""
    stored = catalog.get_rule(code, "corequisite")
    if stored is None:
        return None
    return evaluate(
        stored.rule,
        taken_through,
        stored.original_text,
        verified=stored.verified,
        confirmed_clauses=profile.confirmed.clauses_for(code),
    )


def named_later(
    code: str, term_index: int, placed_at: dict[str, int], catalog: CatalogReader
) -> list[str]:
    """Codes a Needs-review rule names that sit in this or a later term (BR-PRQ-4)."""
    stored = catalog.get_rule(code, "prerequisite")
    named = rule_codes(stored.rule if stored else None)
    return sorted(c for c in named if c in placed_at and placed_at[c] >= term_index)


def overlap_partners(code: str, others: frozenset[str], catalog: CatalogReader) -> list[str]:
    """Courses in `others` that are forbidden overlaps with `code`, either direction (BR-OVL-1)."""
    own = catalog.forbidden_overlaps(code)
    return sorted(
        o for o in others if o != code and (o in own or code in catalog.forbidden_overlaps(o))
    )


@dataclass
class _Walk:
    violations: list[Violation]
    annotated: dict[str, list[PlannedCourse]]


def _walk(plan: Plan, profile: StudentProfile, catalog: CatalogReader) -> _Walk:
    taken = profile.taken()
    horizon = plan_terms(profile.graduation_term)
    blocked = profile.unavailable_terms
    latest = catalog.latest_term()
    out: list[Violation] = []
    annotated: dict[str, list[PlannedCourse]] = {}

    if not placeable_terms(profile):  # BR-HOR-3
        out.append(
            Violation(kind=K.UNAVAILABLE_TERM, detail="No terms are available for planning.")
        )

    for term in plan.ordered_terms():  # OUTSIDE_HORIZON
        if term not in horizon:
            for course in plan.terms[term]:
                out.append(
                    Violation(
                        kind=K.OUTSIDE_HORIZON,
                        course=course.code,
                        term=term,
                        detail=f"{term} is outside the plan ({horizon[0]} to {horizon[-1]}).",
                    )
                )

    for code, pinned in sorted(profile.fixed.items()):  # FIXED_MISPLACED
        if not any(c.code == code for c in plan.terms.get(pinned, [])):
            out.append(
                Violation(
                    kind=K.FIXED_MISPLACED,
                    course=code,
                    term=pinned,
                    detail=f"{code} is pinned to {pinned} but is not planned there.",
                )
            )

    # Term index of the first copy of each code, for order checks.
    placed_at: dict[str, int] = {}
    for index, term in enumerate(horizon):
        for course in plan.terms.get(term, []):
            placed_at.setdefault(course.code, index)

    before: frozenset[str] = taken
    seen: set[str] = set()
    for index, term in enumerate(horizon):
        courses = plan.terms.get(term, [])
        through = before | {c.code for c in courses}
        annotated[term] = []
        for course in courses:
            code = course.code
            info = catalog.get_course(code)
            if info is None:
                out.append(
                    Violation(
                        kind=K.UNKNOWN_COURSE,
                        course=code,
                        term=term,
                        detail=f"{code} is not in the loaded catalog.",
                    )
                )
                annotated[term].append(course)
                continue
            if code in seen:
                out.append(
                    Violation(
                        kind=K.DUPLICATE_COURSE,
                        course=code,
                        term=term,
                        detail=f"{code} appears more than once in the plan.",
                    )
                )
            seen.add(code)
            if code in taken:
                out.append(
                    Violation(
                        kind=K.ALREADY_TAKEN,
                        course=code,
                        term=term,
                        detail=f"{code} is already completed or in progress.",
                    )
                )
            if term in blocked:
                out.append(
                    Violation(
                        kind=K.UNAVAILABLE_TERM,
                        course=code,
                        term=term,
                        detail=f"{term} is marked unavailable.",
                    )
                )
            if not info.credits_min <= course.credits <= info.credits_max:
                out.append(
                    Violation(
                        kind=K.CREDITS_OUT_OF_RANGE,
                        course=code,
                        term=term,
                        detail=f"{code} has {course.credits} credits; allowed "
                        f"{info.credits_min} to {info.credits_max}.",
                    )
                )
            offering: OfferingStatus = offering_status(
                code, term, catalog.offering_terms(code), latest
            )
            if offering.status == "wrong_term":
                out.append(
                    Violation(
                        kind=K.WRONG_OFFERING_TERM,
                        course=code,
                        term=term,
                        detail=f"{code} has not been offered in {term[:2]} terms.",
                    )
                )
            verdict = prereq_verdict(code, before, profile, catalog)
            if verdict.status is Status.NOT_MET:  # BR-PRQ-3
                missing = ", ".join(sorted(verdict.missing))
                out.append(
                    Violation(
                        kind=K.PREREQ_ORDER,
                        course=code,
                        term=term,
                        detail=f"{code} needs {missing} in an earlier term.",
                    )
                )
            elif verdict.status is Status.NEEDS_REVIEW:  # BR-PRQ-4
                later = named_later(code, index, placed_at, catalog)
                if later:
                    out.append(
                        Violation(
                            kind=K.PREREQ_ORDER,
                            course=code,
                            term=term,
                            detail=f"{code} must come after {', '.join(later)}.",
                        )
                    )
            coreq = coreq_verdict(code, through, profile, catalog)
            if coreq is not None and coreq.status is Status.NOT_MET:
                missing = ", ".join(sorted(coreq.missing))
                out.append(
                    Violation(
                        kind=K.COREQ_ORDER,
                        course=code,
                        term=term,
                        detail=f"{code} needs {missing} in the same or an earlier term.",
                    )
                )
            partners = overlap_partners(code, taken, catalog)
            if partners:
                out.append(
                    Violation(
                        kind=K.OVERLAP_TAKEN,
                        course=code,
                        term=term,
                        detail=f"{code} overlaps with {', '.join(partners)}, already taken.",
                    )
                )
            annotated[term].append(
                course.model_copy(update={"verdict": verdict, "offering": offering})
            )
        before = through

    # Overlaps inside the plan: one violation per pair, on the alphabetically first course.
    codes_by_index = sorted(placed_at.items(), key=lambda kv: (kv[1], kv[0]))
    planned = frozenset(c for c, _ in codes_by_index if catalog.has_course(c))
    reported: set[tuple[str, str]] = set()
    for code, _ in codes_by_index:
        if code not in planned:
            continue
        for other in overlap_partners(code, planned, catalog):
            pair = (min(code, other), max(code, other))
            if pair in reported:
                continue
            reported.add(pair)
            first, second = pair
            out.append(
                Violation(
                    kind=K.OVERLAP_IN_PLAN,
                    course=first,
                    term=horizon[placed_at[first]],
                    detail=f"{first} and {second} are forbidden overlaps.",
                )
            )

    for term in horizon:  # credits per non-blocked term (BR-CRD-3)
        if term in blocked:
            continue
        total = term_credits(plan.terms.get(term, []))
        if total > profile.credit_max:
            out.append(
                Violation(
                    kind=K.CREDITS_OVER,
                    term=term,
                    detail=f"{term} has {total} credits; the maximum is {profile.credit_max}.",
                )
            )
        elif total < profile.credit_min:
            out.append(
                Violation(
                    kind=K.CREDITS_UNDER,
                    term=term,
                    detail=f"{term} has {total} credits; the minimum is {profile.credit_min}.",
                )
            )
    return _Walk(out, annotated)


def validate_plan(plan: Plan, profile: StudentProfile, catalog: CatalogReader) -> list[Violation]:
    """Every rule violation in `plan`; empty means the plan is valid (BR-VAL-1, BR-VAL-2)."""
    return _walk(plan, profile, catalog).violations


def annotate_plan(plan: Plan, profile: StudentProfile, catalog: CatalogReader) -> Plan:
    """A copy of `plan` with each course's verdict and offering status filled in, for display.

    Terms outside the horizon are dropped from the copy; validate first (FR-6.7).
    """
    walk = _walk(plan, profile, catalog)
    return Plan(terms={t: walk.annotated[t] for t in sorted(walk.annotated, key=term_key)})
