"""Properties P-C15-1, P-C15-2 (models) and P-C16-1 to P-C16-5 (terms).

Each property names its PBT-01 category (business-logic-model.md section 8).
"""

from hypothesis import given
from hypothesis import strategies as st

from course_planner.planner.fixer import fix_plan
from course_planner.planner.models import (
    HORIZON,
    FixResult,
    Plan,
    PlanChange,
    ProfileChange,
    StudentProfile,
    term_key,
    term_type,
)
from course_planner.planner.terms import (
    extension_term,
    offering_status,
    overlaps,
    plan_terms,
    recent_window,
    term_credits,
)
from course_planner.planner.validator import validate_plan
from tests.support.strategies import (
    ALL_CODES,
    CATALOG,
    course,
    profile_and_plan,
    profiles,
)

TERMS = st.sampled_from([f"{s}{y:02d}" for y in range(20, 31) for s in ("SP", "FA")])


# P-C15-1 Round-trip -------------------------------------------------------------------------
@given(profiles())
def test_profile_json_round_trip(profile: StudentProfile) -> None:
    assert StudentProfile.model_validate_json(profile.model_dump_json()) == profile


@given(profile_and_plan())
def test_plan_and_fix_result_json_round_trip(pair: tuple[StudentProfile, Plan]) -> None:
    profile, plan = pair
    assert Plan.model_validate_json(plan.model_dump_json()) == plan
    result = fix_plan(plan, validate_plan(plan, profile, CATALOG), profile, CATALOG)
    assert FixResult.model_validate_json(result.model_dump_json()) == result


@given(st.sampled_from(ALL_CODES), st.sampled_from(list(HORIZON)), st.integers(0, 30))
def test_changes_json_round_trip(code: str, term: str, credits: int) -> None:
    for change in (
        PlanChange(action="move", code=code, term=term),
        PlanChange(action="set_credits", code=code, credits=credits),
    ):
        assert PlanChange.model_validate_json(change.model_dump_json()) == change
    pc = ProfileChange(field="confirm_items", course=code, items=("clause-1", code))
    assert ProfileChange.model_validate_json(pc.model_dump_json()) == pc


# P-C15-2 Invariant --------------------------------------------------------------------------
@given(profiles())
def test_taken_contains_all_sources(profile: StudentProfile) -> None:
    taken = profile.taken()
    assert set(profile.completed) <= taken
    assert set(profile.in_progress) <= taken
    assert profile.confirmed.codes_from_checklist <= taken


# P-C16-1 Invariant --------------------------------------------------------------------------
@given(st.sampled_from([f"{s}{y:02d}" for y in range(27, 32) for s in ("SP", "FA")]))
def test_plan_terms_shape(graduation: str) -> None:
    terms = plan_terms(graduation)
    assert 1 <= len(terms) <= 4
    assert terms == sorted(terms, key=term_key)
    assert set(terms) <= set(HORIZON)
    assert all(term_key(t) <= term_key(graduation) for t in terms)


# P-C16-2 Commutativity and induction --------------------------------------------------------
@given(
    st.lists(st.sampled_from(ALL_CODES), max_size=8),
    st.lists(st.sampled_from(ALL_CODES), max_size=8),
    st.randoms(),
)
def test_term_credits_order_free_and_additive(a: list[str], b: list[str], rnd) -> None:  # type: ignore[no-untyped-def]
    xs, ys = [course(c) for c in a], [course(c) for c in b]
    shuffled = list(xs)
    rnd.shuffle(shuffled)
    assert term_credits(shuffled) == term_credits(xs)
    assert term_credits(xs + ys) == term_credits(xs) + term_credits(ys)


# P-C16-3 Oracle -----------------------------------------------------------------------------
def _reference_status(term: str, history: list[str], latest: str) -> tuple[str, str]:
    fs = [t for t in history if t[:2] in ("FA", "SP")]
    if not fs:
        return ("uncertain", "no_history")
    if term_type(term) not in {term_type(t) for t in fs}:
        return ("wrong_term", "none")
    year, fall = term_key(latest)
    idx = year * 2 + fall
    window = {t for t in fs if 0 <= idx - (term_key(t)[0] * 2 + term_key(t)[1]) < 4}
    if not any(term_type(t) == term_type(term) for t in window):
        return ("uncertain", "not_recent")
    return ("ok", "none")


@given(
    st.sampled_from(list(HORIZON)),
    st.lists(TERMS | st.sampled_from(["SU24", "WI25"]), max_size=6),
    st.sampled_from(["SP26", "FA26", "SP25"]),
)
def test_offering_status_matches_reference(term: str, history: list[str], latest: str) -> None:
    history = [h for h in history if h[:2] not in ("FA", "SP") or term_key(h) <= term_key(latest)]
    status = offering_status("X 1000", term, history, latest)
    assert (status.status, status.reason) == _reference_status(term, history, latest)
    assert len(recent_window(latest)) == 4


# P-C16-4 Commutativity ----------------------------------------------------------------------
@given(
    st.lists(st.sampled_from(ALL_CODES), max_size=6, unique=True),
    st.frozensets(st.sampled_from(ALL_CODES), max_size=4),
)
def test_overlaps_symmetric(codes: list[str], taken: frozenset[str]) -> None:
    pairs = overlaps(codes, taken, CATALOG.forbidden_overlaps)
    flipped = overlaps(list(reversed(codes)), taken, CATALOG.forbidden_overlaps)
    assert pairs == flipped
    for a, b in pairs:
        assert a < b
        assert b in CATALOG.forbidden_overlaps(a) or a in CATALOG.forbidden_overlaps(b)


# P-C16-5 Invariant --------------------------------------------------------------------------
@given(profiles(allow_no_placeable=True))
def test_extension_term_only_below_four_terms(profile: StudentProfile) -> None:
    extra = extension_term(profile)
    if extra is not None:
        assert len(plan_terms(profile.graduation_term)) < 4
        assert extra not in profile.unavailable_terms
        assert term_key(extra) > term_key(plan_terms(profile.graduation_term)[-1])
