"""C15 Planning Models: example-based tests."""

import pytest
from pydantic import ValidationError

from course_planner.planner import (
    ConfirmedPrerequisites,
    FixResult,
    PlanChange,
    PlanConflict,
    RelaxOption,
    StudentProfile,
)
from course_planner.planner.errors import PlannerInputError
from tests.support.strategies import make_plan, make_profile


def test_profile_taken_includes_completed_in_progress_and_checklist_codes() -> None:
    profile = make_profile(
        completed=["CS 1110"],
        in_progress=["MATH 1920"],
        confirmed=ConfirmedPrerequisites(codes_from_checklist=frozenset({"CS 2800"})),
    )
    assert profile.taken() == {"CS 1110", "MATH 1920", "CS 2800"}


@pytest.mark.parametrize(("low", "high"), [(0, 12), (12, 31), (18, 12)])
def test_profile_rejects_invalid_credit_range(low: int, high: int) -> None:
    with pytest.raises(ValidationError, match="Credit range"):
        make_profile(credit_min=low, credit_max=high)


def test_profile_pin_outside_horizon_names_allowed_terms() -> None:  # US-1.3
    with pytest.raises(ValidationError, match="SP27, FA27, SP28, FA28"):
        make_profile(fixed={"MATH 2940": "FA29"})


def test_profile_pin_after_graduation_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Allowed terms: SP27, FA27"):
        make_profile(graduation_term="FA27", fixed={"MATH 2940": "SP28"})


def test_profile_graduation_before_sp27_is_rejected() -> None:
    with pytest.raises(ValidationError, match="before SP27"):
        make_profile(graduation_term="FA26")


def test_profile_rejects_more_than_80_codes() -> None:
    codes = [f"CS {1000 + i}" for i in range(81)]
    with pytest.raises(ValidationError, match="at most 80"):
        make_profile(completed=codes)


def test_profile_rejects_bad_course_code_and_extra_fields() -> None:
    with pytest.raises(ValidationError):
        make_profile(completed=["cs1110"])
    with pytest.raises(ValidationError):
        make_profile(name="Maya")  # FR-1.8: no personal fields


def test_profile_rejects_long_text() -> None:
    with pytest.raises(ValidationError):
        make_profile(interests="x" * 501)


def test_planner_input_error_is_a_value_error_with_public_message() -> None:
    err = PlannerInputError("safe text")
    assert isinstance(err, ValueError)
    assert err.public_message == "safe text"


def test_plan_change_requires_fields_for_its_action() -> None:
    with pytest.raises(ValidationError, match="missing a course or term"):
        PlanChange(action="move", code="CS 2110")
    assert PlanChange(action="block_term", term="FA27").term == "FA27"


def test_fix_result_holds_exactly_one_of_plan_or_conflict() -> None:
    conflict = PlanConflict(
        unplaced=("CS 2110",), summary="x", options=(RelaxOption(kind="number_of_courses"),)
    )
    with pytest.raises(ValidationError):
        FixResult(plan=None)
    with pytest.raises(ValidationError):
        FixResult(plan=make_plan({}), conflict=conflict)
    assert FixResult(plan=None, conflict=conflict).conflict is conflict


def test_conflict_needs_a_cause_and_an_option() -> None:
    with pytest.raises(ValidationError):
        PlanConflict(summary="x", options=(RelaxOption(kind="number_of_courses"),))
    with pytest.raises(ValidationError):
        PlanConflict(unplaced=("CS 2110",), summary="x", options=())


def test_plan_locate_and_codes_follow_term_order() -> None:
    plan = make_plan({"FA27": ["CS 2110"], "SP27": ["CS 1110"]})
    assert plan.codes() == ["CS 1110", "CS 2110"]
    assert plan.locate("CS 2110") is not None
    assert plan.locate("CS 9999") is None


def test_profile_is_immutable() -> None:
    profile = make_profile()
    with pytest.raises(ValidationError):
        profile.credit_min = 3  # type: ignore[misc]
    assert isinstance(profile, StudentProfile)
