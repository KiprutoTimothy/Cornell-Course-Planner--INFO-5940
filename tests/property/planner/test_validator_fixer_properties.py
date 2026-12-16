"""Properties P-C17-1 to P-C17-5 (validator) and P-C18-1 to P-C18-6 (fixer)."""

import itertools

from hypothesis import assume, example, given
from hypothesis import strategies as st

from course_planner.planner import ViolationKind, fix_plan, validate_plan
from course_planner.planner.models import Plan, PlannedCourse, StudentProfile
from course_planner.planner.terms import extension_term, placeable_terms, plan_terms, term_credits
from course_planner.prereq import Status, evaluate
from tests.support.strategies import (
    CATALOG,
    course,
    make_profile,
    perturbed_plans,
    placement,
    profile_and_plan,
    valid_plans,
)

ANY_PLAN = st.one_of(profile_and_plan(), perturbed_plans())

K = ViolationKind


def violation_set(plan: Plan, profile: StudentProfile) -> set[tuple[K, str | None, str | None]]:
    return {(v.kind, v.course, v.term) for v in validate_plan(plan, profile, CATALOG)}


# P-C17-1 Oracle -----------------------------------------------------------------------------
@given(valid_plans())
def test_generated_valid_plans_have_no_violations(pair: tuple[StudentProfile, Plan]) -> None:
    profile, plan = pair
    assert validate_plan(plan, profile, CATALOG) == []


# P-C17-2 Invariant (metamorphic) ------------------------------------------------------------
@given(valid_plans(), st.data())
def test_course_at_or_before_its_prerequisite_is_flagged(
    pair: tuple[StudentProfile, Plan], data: st.DataObject
) -> None:
    profile, plan = pair
    horizon = plan_terms(profile.graduation_term)
    prereq_term = placement(plan)["MATH 1920"][0]
    early = [t for t in horizon if horizon.index(t) <= horizon.index(prereq_term)]
    target = data.draw(st.sampled_from(early))
    terms = {t: list(cs) for t, cs in plan.terms.items()}
    terms[target].append(course("MATH 2940"))
    assert (K.PREREQ_ORDER, "MATH 2940", target) in violation_set(Plan(terms=terms), profile)


# P-C17-3 Invariant (metamorphic) ------------------------------------------------------------
@given(valid_plans(), st.data())
def test_credit_limits_are_flagged(pair: tuple[StudentProfile, Plan], data: st.DataObject) -> None:
    profile, plan = pair
    term = data.draw(st.sampled_from(placeable_terms(profile)))
    total = term_credits(plan.terms[term])
    if total > 1:
        tight = profile.model_copy(update={"credit_min": 1, "credit_max": total - 1})
        assert (K.CREDITS_OVER, None, term) in violation_set(plan, tight)
    high = profile.model_copy(update={"credit_min": total + 1, "credit_max": 30})
    assert (K.CREDITS_UNDER, None, term) in violation_set(plan, high)


# P-C17-4 Commutativity ----------------------------------------------------------------------
@given(profile_and_plan(), st.randoms())
def test_course_order_inside_a_term_does_not_matter(
    pair: tuple[StudentProfile, Plan],
    rnd,  # type: ignore[no-untyped-def]
) -> None:
    profile, plan = pair
    shuffled = {t: rnd.sample(cs, len(cs)) for t, cs in plan.terms.items()}
    assert violation_set(Plan(terms=shuffled), profile) == violation_set(plan, profile)


# P-C17-5 Easy verification ------------------------------------------------------------------
def _independent_check(plan: Plan, profile: StudentProfile) -> None:
    taken = profile.taken()
    before = set(taken)
    for term in plan_terms(profile.graduation_term):
        courses = plan.terms.get(term, [])
        for c in courses:
            stored = CATALOG.get_rule(c.code, "prerequisite")
            if stored is not None:
                verdict = evaluate(
                    stored.rule,
                    frozenset(before),
                    "",
                    stored.verified,
                    profile.confirmed.clauses_for(c.code),
                )
                assert verdict.status is not Status.NOT_MET
            assert term not in profile.unavailable_terms
        if term not in profile.unavailable_terms:
            assert profile.credit_min <= term_credits(courses) <= profile.credit_max
        before |= {c.code for c in courses}


@given(ANY_PLAN)
def test_any_plan_without_violations_passes_an_independent_check(
    pair: tuple[StudentProfile, Plan],
) -> None:
    profile, plan = pair
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    if result.plan is not None:
        _independent_check(result.plan, profile)


# P-C18-1 Invariant (NFR-7.2) ----------------------------------------------------------------
@given(ANY_PLAN)
@example((make_profile(credit_max=4), Plan(terms={"SP27": [course("CS 1110"), course("CS 2110")]})))
def test_fixer_output_passes_validator_or_is_conflict(pair: tuple[StudentProfile, Plan]) -> None:
    profile, plan = pair
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    assert (result.plan is None) != (result.conflict is None)
    if result.plan is not None:
        assert validate_plan(result.plan, profile, CATALOG) == []


# P-C18-2 Invariant --------------------------------------------------------------------------
@given(ANY_PLAN, st.data())
def test_pinned_and_protected_courses_keep_their_terms(
    pair: tuple[StudentProfile, Plan], data: st.DataObject
) -> None:
    profile, plan = pair
    before = placement(plan)
    eligible = sorted(
        c
        for c in before
        if CATALOG.has_course(c) and c not in profile.taken() and c not in profile.fixed
    )
    protected = frozenset(
        data.draw(st.lists(st.sampled_from(eligible), unique=True, max_size=2)) if eligible else []
    )
    result = fix_plan(
        plan, validate_plan(plan, profile, CATALOG), profile, CATALOG, protected=protected
    )
    if result.plan is not None:
        after = placement(result.plan)
        for code, term in profile.fixed.items():
            assert after[code][0] == term
        for code in protected:
            assert after[code][0] == before[code][0]


# P-C18-3 Invariant (Q1:A) -------------------------------------------------------------------
@given(ANY_PLAN)
def test_fixer_drops_nothing_chosen(pair: tuple[StudentProfile, Plan]) -> None:
    profile, plan = pair
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    chosen = {c for c in plan.codes() if CATALOG.has_course(c) and c not in profile.taken()}
    chosen |= {c for c in profile.fixed if c not in profile.taken()}
    if result.plan is not None:
        assert set(result.plan.codes()) == chosen
        assert len(result.plan.codes()) == len(chosen)  # no duplicates left
    else:
        assert result.conflict is not None


# P-C18-4 Idempotence ------------------------------------------------------------------------
@given(perturbed_plans())
def test_fixing_twice_changes_nothing(pair: tuple[StudentProfile, Plan]) -> None:
    profile, plan = pair
    first = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    assume(first.plan is not None)
    assert first.plan is not None
    second = fix_plan(first.plan, validate_plan(first.plan, profile, CATALOG), profile, CATALOG)
    assert second.plan == first.plan and second.changes == ()


# P-C18-5 Invariant (Q9:A) -------------------------------------------------------------------
@given(ANY_PLAN)
def test_conflicts_have_options_and_add_semester_only_when_free(
    pair: tuple[StudentProfile, Plan],
) -> None:
    profile, plan = pair
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    if result.conflict is not None:
        kinds = [o.kind for o in result.conflict.options]
        assert kinds
        assert ("add_semester" in kinds) == (extension_term(profile) is not None)
        for option in result.conflict.options:
            if option.kind == "move_fixed_course":
                assert option.courses[0] in profile.fixed


# P-C18-6 Oracle (added in Code Generation) ---------------------------------------------------
@given(perturbed_plans())
def test_fixer_finds_a_plan_whenever_moves_alone_can(pair: tuple[StudentProfile, Plan]) -> None:
    """Brute force over every term assignment of the chosen courses (small plans only)."""
    profile, plan = pair
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    if result.plan is not None:
        return
    codes = sorted(
        {c for c in plan.codes() if CATALOG.has_course(c) and c not in profile.taken()}
        | set(profile.fixed)
    )
    terms = plan_terms(profile.graduation_term)
    assume(len(terms) ** len(codes) <= 20_000)
    for assignment in itertools.product(terms, repeat=len(codes)):
        layout: dict[str, list[PlannedCourse]] = {t: [] for t in terms}
        for code, term in zip(codes, assignment, strict=True):
            layout[term].append(course(code))
        assert validate_plan(Plan(terms=layout), profile, CATALOG) != [], (
            f"moves alone give a valid plan: {dict(zip(codes, assignment, strict=True))}"
        )
