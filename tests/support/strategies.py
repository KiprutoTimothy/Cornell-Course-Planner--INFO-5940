"""Builders and Hypothesis generators for U3 tests (PBT-07).

Generators draw codes from the fixture catalog, terms from the horizon, credits from each
course's range, and pins and blocked terms consistent with the profile rules.
"""

from typing import Any

from hypothesis import strategies as st

from course_planner.planner.models import HORIZON, Plan, PlannedCourse, StudentProfile, plan_terms
from tests.support.fixture_catalog import FixtureCatalog, standard_catalog

CATALOG = standard_catalog()
ALL_CODES = sorted(CATALOG.courses)
UNKNOWN_CODE = "ZZZ 9999"
FREE_COURSES = ["CS 1110", "MATH 1920", "STSCI 2150", "INFO 1998"]  # no rules, both terms
GRADUATION_TERMS = ["SP27", "FA27", "SP28", "FA28", "SP29"]


def make_profile(**overrides: Any) -> StudentProfile:
    data: dict[str, Any] = {
        "student_type": "undergraduate",
        "program": "Information Science",
        "college": "CIS",
        "year": "junior",
        "graduation_term": "FA28",
        "credit_min": 1,
        "credit_max": 30,
    }
    data.update(overrides)
    return StudentProfile.model_validate(data)


def course(
    code: str, catalog: FixtureCatalog = CATALOG, credits: int | None = None, fixed: bool = False
) -> PlannedCourse:
    info = catalog.courses.get(code)
    low, high = (info.credits_min, info.credits_max) if info else (4, 4)
    return PlannedCourse(
        code=code,
        credits=low if credits is None else credits,
        credits_min=low,
        credits_max=high,
        fixed=fixed,
    )


def make_plan(layout: dict[str, list[str]], catalog: FixtureCatalog = CATALOG) -> Plan:
    return Plan(terms={term: [course(c, catalog) for c in codes] for term, codes in layout.items()})


def placement(plan: Plan) -> dict[str, tuple[str, int]]:
    """code -> (term, credits) for the first copy of each code."""
    out: dict[str, tuple[str, int]] = {}
    for term in plan.ordered_terms():
        for c in plan.terms[term]:
            out.setdefault(c.code, (term, c.credits))
    return out


@st.composite
def profiles(draw: st.DrawFn, allow_no_placeable: bool = False) -> StudentProfile:
    graduation = draw(st.sampled_from(GRADUATION_TERMS))
    horizon = plan_terms(graduation)
    blocked = draw(st.frozensets(st.sampled_from(list(HORIZON)), max_size=2))
    if not allow_no_placeable and all(t in blocked for t in horizon):
        blocked = frozenset()
    credit_min = draw(st.integers(1, 8))
    credit_max = draw(st.integers(credit_min, 20))
    taken = draw(
        st.lists(
            st.sampled_from(["CS 1110", "MATH 1920", "CS 1112", "STSCI 2150"]),
            unique=True,
            max_size=3,
        )
    )
    split = draw(st.integers(0, len(taken)))
    return make_profile(
        graduation_term=graduation,
        unavailable_terms=blocked,
        credit_min=credit_min,
        credit_max=credit_max,
        completed=taken[:split],
        in_progress=taken[split:],
        avoid_topics=draw(st.sampled_from(["", "hardware", "statistics; biology"])),
    )


@st.composite
def profile_and_plan(draw: st.DrawFn, with_noise: bool = True) -> tuple[StudentProfile, Plan]:
    """A profile and a random (usually invalid) plan; pins are drawn from the plan's courses."""
    profile = draw(profiles())
    horizon = plan_terms(profile.graduation_term)
    pool = ALL_CODES + ([UNKNOWN_CODE] if with_noise else [])
    layout: dict[str, list[PlannedCourse]] = {}
    for term in horizon:
        codes = draw(st.lists(st.sampled_from(pool), max_size=3, unique=not with_noise))
        entries = []
        for code in codes:
            info = CATALOG.courses.get(code)
            low, high = (info.credits_min, info.credits_max) if info else (4, 4)
            credits = draw(st.integers(low, high)) if high > low else low
            entries.append(
                PlannedCourse(code=code, credits=credits, credits_min=low, credits_max=high)
            )
        layout[term] = entries
    plan = Plan(terms=layout)
    candidates = sorted(
        {
            (c.code, t)
            for t in horizon
            for c in layout[t]
            if c.code in CATALOG.courses and c.code not in profile.taken()
        }
    )
    by_code: dict[str, str] = {}
    for code, term in candidates:
        by_code.setdefault(code, term)
    pinned_codes = (
        draw(st.lists(st.sampled_from(sorted(by_code)), unique=True, max_size=2)) if by_code else []
    )
    if pinned_codes:
        profile = profile.model_copy(update={"fixed": {c: by_code[c] for c in pinned_codes}})
    return profile, plan


@st.composite
def valid_plans(draw: st.DrawFn) -> tuple[StudentProfile, Plan]:
    """Oracle generator (P-C17-1): rule-free courses spread over every placeable term."""
    graduation = draw(st.sampled_from(GRADUATION_TERMS))
    horizon = plan_terms(graduation)
    blocked = draw(st.frozensets(st.sampled_from(horizon), max_size=len(horizon) - 1))
    placeable = [t for t in horizon if t not in blocked]
    pool = draw(st.permutations(FREE_COURSES))
    layout: dict[str, list[str]] = {t: [] for t in horizon}
    for i, code in enumerate(pool):
        term = placeable[i] if i < len(placeable) else draw(st.sampled_from(placeable))
        layout[term].append(code)
    profile = make_profile(
        graduation_term=graduation, unavailable_terms=blocked, credit_min=1, credit_max=30
    )
    return profile, make_plan(layout)


@st.composite
def perturbed_plans(draw: st.DrawFn) -> tuple[StudentProfile, Plan]:
    """A valid plan with random damage the Fixer can usually repair (PBT-07).

    Courses are moved to random horizon terms (blocked ones included), courses with
    prerequisites in the plan are added in random terms, and some copies are duplicated.
    """
    profile, plan = draw(valid_plans())
    horizon = plan_terms(profile.graduation_term)
    layout: dict[str, list[PlannedCourse]] = {t: [] for t in horizon}
    for term in horizon:
        for c in plan.terms.get(term, []):
            target = draw(st.sampled_from(horizon)) if draw(st.booleans()) else term
            layout[target].append(c)
    extras = draw(
        st.lists(
            st.sampled_from(
                ["CS 2110", "CS 2800", "MATH 2940", "INFO 2950", "ORIE 3500", "BTRY 3010"]
            ),
            unique=True,
            max_size=3,
        )
    )
    for code in extras:
        layout[draw(st.sampled_from(horizon))].append(course(code))
    if draw(st.booleans()) and plan.codes():
        layout[draw(st.sampled_from(horizon))].append(course(draw(st.sampled_from(plan.codes()))))
    return profile, Plan(terms=layout)
