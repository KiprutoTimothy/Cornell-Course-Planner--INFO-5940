"""C17 Plan Validator: example-based tests (US-6.1, US-1.3, US-1.4, US-6.2)."""

from course_planner.planner import (
    ConfirmedPrerequisites,
    ViolationKind,
    annotate_plan,
    validate_plan,
)
from course_planner.planner.models import Plan
from course_planner.prereq import Status
from tests.support.strategies import CATALOG, course, make_plan, make_profile

K = ViolationKind


def kinds(plan: Plan, **profile: object) -> set[tuple[ViolationKind, str | None, str | None]]:
    return {
        (v.kind, v.course, v.term) for v in validate_plan(plan, make_profile(**profile), CATALOG)
    }


FULL = {"SP27": ["CS 1110"], "FA27": ["MATH 1920"], "SP28": ["STSCI 2150"], "FA28": ["INFO 1998"]}


def test_validator_accepts_a_valid_plan() -> None:
    assert validate_plan(make_plan(FULL), make_profile(), CATALOG) == []


def test_validator_flags_prerequisite_in_same_term() -> None:
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2110"]})
    assert (K.PREREQ_ORDER, "CS 2110", "SP27") in kinds(plan)


def test_validator_accepts_prerequisite_in_earlier_term() -> None:
    plan = make_plan({**FULL, "FA27": ["MATH 1920", "CS 2110"]})
    assert kinds(plan) == set()


def test_validator_counts_completed_and_in_progress_courses() -> None:  # FR-1.3
    plan = make_plan({**FULL, "SP27": ["CS 2800"], "FA27": ["MATH 2940"]})
    assert kinds(plan, completed=["CS 1110"], in_progress=["MATH 1920"]) == set()


def test_validator_any_of_rule_met_by_one_branch() -> None:
    plan = make_plan({**FULL, "SP27": ["CS 2110"]})
    assert kinds(plan, completed=["CS 1112"]) == set()


def test_validator_needs_review_is_allowed_but_named_codes_keep_order() -> None:  # Q3:A
    profile = dict(completed=["CS 1110", "MATH 1920"])
    ok = make_plan({**FULL, "SP27": ["CS 2110"], "FA27": ["MATH 2940"], "SP28": ["CS 4780"]})
    assert kinds(ok, **profile) == set()
    bad = make_plan({**FULL, "SP27": ["CS 2110", "CS 4780"], "FA27": ["MATH 2940"]})
    assert (K.PREREQ_ORDER, "CS 4780", "SP27") in kinds(bad, **profile)


def test_validator_confirmed_clause_makes_met_student_confirmed() -> None:  # US-1.4
    profile = make_profile(
        completed=["CS 2110", "MATH 2940"],
        confirmed=ConfirmedPrerequisites(clauses={"CS 4780": frozenset({"cs4780-equiv"})}),
    )
    plan = make_plan({**FULL, "SP27": ["CS 4780"]})
    assert validate_plan(plan, profile, CATALOG) == []
    shown = annotate_plan(plan, profile, CATALOG).terms["SP27"][0]
    assert shown.verdict is not None
    assert shown.verdict.status is Status.MET and shown.verdict.student_confirmed


def test_validator_unverified_parse_is_needs_review_and_allowed() -> None:
    plan = make_plan({**FULL, "SP27": ["INFO 3300"]})
    assert kinds(plan) == set()
    shown = annotate_plan(plan, make_profile(), CATALOG).terms["SP27"][0]
    assert shown.verdict is not None and shown.verdict.status is Status.NEEDS_REVIEW


def test_validator_corequisite_same_term_ok_later_term_not() -> None:
    same = make_plan({**FULL, "FA27": ["INFO 2950", "STSCI 2150"], "SP28": ["MATH 1920"]})
    assert kinds(same) == set()
    later = make_plan({**FULL, "FA27": ["INFO 2950"], "SP28": ["STSCI 2150"]})
    assert (K.COREQ_ORDER, "INFO 2950", "FA27") in kinds(later)


def test_validator_flags_unavailable_term() -> None:  # US-1.3
    plan = make_plan({**FULL, "FA27": ["MATH 1920"]})
    assert (K.UNAVAILABLE_TERM, "MATH 1920", "FA27") in kinds(
        plan, unavailable_terms=frozenset({"FA27"})
    )


def test_validator_blocked_term_has_no_credit_minimum() -> None:
    plan = make_plan({**FULL, "FA27": []})
    assert kinds(plan, unavailable_terms=frozenset({"FA27"})) == set()


def test_validator_flags_credits_over_and_under() -> None:  # Q2:A
    plan = make_plan({**FULL, "SP27": ["CS 1110", "CS 2800"], "FA28": ["INFO 1998"]})
    found = kinds(plan, credit_min=4, credit_max=6)
    assert (K.CREDITS_OVER, None, "SP27") in found
    assert (K.CREDITS_UNDER, None, "FA28") in found


def test_validator_flags_course_credits_outside_catalog_range() -> None:
    plan = Plan(terms={**make_plan(FULL).terms, "SP27": [course("CS 1110", credits=7)]})
    assert (K.CREDITS_OUT_OF_RANGE, "CS 1110", "SP27") in kinds(plan)


def test_validator_flags_fall_only_course_in_spring() -> None:  # US-6.2
    plan = make_plan({**FULL, "SP28": ["ORIE 3500"]})
    assert (K.WRONG_OFFERING_TERM, "ORIE 3500", "SP28") in kinds(plan)


def test_validator_uncertain_offering_is_not_a_violation() -> None:  # BR-OFF-4
    plan = make_plan({**FULL, "SP28": ["INFO 4940"], "FA28": ["BTRY 3010"]})
    assert kinds(plan) == set()
    shown = annotate_plan(plan, make_profile(), CATALOG).terms["SP28"][0]
    assert shown.offering is not None and shown.offering.status == "uncertain"


def test_validator_flags_overlaps_with_taken_and_inside_plan() -> None:
    plan = make_plan({**FULL, "SP27": ["CS 1112"], "SP28": ["CS 2110"], "FA28": ["CS 2112"]})
    found = kinds(plan, completed=["CS 1110"])
    assert (K.OVERLAP_TAKEN, "CS 1112", "SP27") in found
    assert (K.OVERLAP_IN_PLAN, "CS 2110", "SP28") in found


def test_validator_flags_unknown_duplicate_and_taken_codes() -> None:
    plan = make_plan({**FULL, "SP27": ["ZZZ 9999", "CS 1110"], "FA27": ["CS 1110", "MATH 1920"]})
    found = kinds(plan, completed=["MATH 1920"])
    assert (K.UNKNOWN_COURSE, "ZZZ 9999", "SP27") in found
    assert (K.DUPLICATE_COURSE, "CS 1110", "FA27") in found
    assert (K.ALREADY_TAKEN, "MATH 1920", "FA27") in found


def test_validator_flags_terms_outside_horizon() -> None:
    plan = make_plan({**FULL, "SP29": ["CS 2800"]})
    assert (K.OUTSIDE_HORIZON, "CS 2800", "SP29") in kinds(plan)
    short = make_plan({"SP27": ["CS 1110"], "FA27": ["MATH 1920"], "SP28": ["CS 2800"]})
    assert (K.OUTSIDE_HORIZON, "CS 2800", "SP28") in kinds(short, graduation_term="FA27")


def test_validator_flags_pinned_course_not_in_its_term() -> None:  # US-1.3
    plan = make_plan({**FULL, "FA27": ["MATH 1920", "MATH 2940"]})
    found = kinds(plan, fixed={"MATH 2940": "SP27"}, completed=["MATH 1920"])
    assert (K.FIXED_MISPLACED, "MATH 2940", "SP27") in found


def test_validator_no_placeable_terms_is_a_violation() -> None:
    found = kinds(make_plan({}), graduation_term="SP27", unavailable_terms=frozenset({"SP27"}))
    assert any(kind is K.UNAVAILABLE_TERM and course is None for kind, course, _ in found)


def test_validator_is_deterministic() -> None:
    plan = make_plan({**FULL, "SP27": ["CS 2110", "ORIE 3500"]})
    profile = make_profile()
    assert validate_plan(plan, profile, CATALOG) == validate_plan(plan, profile, CATALOG)


def test_validator_details_hold_no_free_text() -> None:  # BR-VAL-4
    profile = make_profile(interests="secret interest", avoid_topics="secret topic")
    plan = make_plan({**FULL, "SP27": ["CS 2110"]})
    assert all("secret" not in v.detail for v in validate_plan(plan, profile, CATALOG))
