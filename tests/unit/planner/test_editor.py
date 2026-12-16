"""C20 Plan Editor: example-based tests (US-7.1, US-7.3, US-1.4, FR-7.4)."""

import pytest

from course_planner.planner import (
    PlanChange,
    PlannerInputError,
    ProfileChange,
    apply_plan_change,
    apply_profile_change,
)
from tests.support.strategies import CATALOG, make_plan, make_profile, placement

FULL = {"SP27": ["CS 1110"], "FA27": ["MATH 1920"], "SP28": ["STSCI 2150"], "FA28": ["INFO 1998"]}


def edit(change: PlanChange, **profile: object):  # type: ignore[no-untyped-def]
    return apply_plan_change(make_plan(FULL), change, make_profile(**profile), CATALOG)


def test_editor_move_keeps_other_courses_in_place() -> None:  # FR-7.4
    result = edit(PlanChange(action="move", code="MATH 1920", term="SP28"))
    after = placement(result.plan)
    assert after["MATH 1920"][0] == "SP28"
    for code in ("CS 1110", "STSCI 2150", "INFO 1998"):
        assert after[code] == placement(make_plan(FULL))[code]
    assert result.protected == {"MATH 1920"}
    assert result.changed == ("moved MATH 1920 from FA27 to SP28",)


def test_editor_move_of_pinned_course_updates_pin() -> None:  # BR-EDT-6
    result = edit(
        PlanChange(action="move", code="MATH 1920", term="SP28"), fixed={"MATH 1920": "FA27"}
    )
    assert result.profile.fixed == {"MATH 1920": "SP28"}


def test_editor_swap_puts_new_course_in_old_term() -> None:
    result = edit(PlanChange(action="swap", old_code="STSCI 2150", new_code="ORIE 3500"))
    assert placement(result.plan)["ORIE 3500"][0] == "SP28"
    assert "STSCI 2150" not in result.plan.codes()
    assert result.protected == {"ORIE 3500"}


def test_editor_add_uses_catalog_minimum_credits() -> None:  # F4:B
    result = edit(PlanChange(action="add", code="INFO 4940", term="SP28"))
    added = result.plan.locate("INFO 4940")
    assert added is not None and added[1].credits == 1 and added[1].variable_credits


def test_editor_remove_clears_pin() -> None:
    result = edit(PlanChange(action="remove", code="MATH 1920"), fixed={"MATH 1920": "FA27"})
    assert "MATH 1920" not in result.plan.codes()
    assert result.profile.fixed == {}
    assert result.protected == frozenset()


def test_editor_set_credits_within_range() -> None:
    plan = make_plan({**FULL, "SP28": ["INFO 4940"]})
    result = apply_plan_change(
        plan, PlanChange(action="set_credits", code="INFO 4940", credits=3), make_profile(), CATALOG
    )
    found = result.plan.locate("INFO 4940")
    assert found is not None and found[1].credits == 3
    with pytest.raises(PlannerInputError, match="1 to 4 credits"):
        apply_plan_change(
            plan,
            PlanChange(action="set_credits", code="INFO 4940", credits=5),
            make_profile(),
            CATALOG,
        )


def test_editor_block_term_leaves_courses_for_validator() -> None:  # BR-EDT-5
    result = edit(PlanChange(action="block_term", term="FA27"))
    assert "FA27" in result.profile.unavailable_terms
    assert placement(result.plan)["MATH 1920"][0] == "FA27"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (PlanChange(action="add", code="ZZZ 9999", term="SP27"), "not in the loaded catalog"),
        (PlanChange(action="add", code="CS 1110", term="SP28"), "already in your plan"),
        (PlanChange(action="remove", code="CS 2800"), "not in your plan"),
        (PlanChange(action="move", code="CS 1110", term="SP29"), "outside the plan"),
        (PlanChange(action="block_term", term="SP29"), "outside the plan"),
    ],
)
def test_editor_rejects_invalid_changes(change: PlanChange, message: str) -> None:
    with pytest.raises(PlannerInputError, match=message):
        edit(change)


def test_editor_rejects_adding_taken_course() -> None:
    with pytest.raises(PlannerInputError, match="already in your completed"):
        edit(PlanChange(action="add", code="CS 2800", term="SP28"), completed=["CS 2800"])


def test_editor_does_not_modify_the_input_plan() -> None:  # BR-EDT-1
    plan = make_plan(FULL)
    apply_plan_change(
        plan, PlanChange(action="move", code="CS 1110", term="FA28"), make_profile(), CATALOG
    )
    assert placement(plan)["CS 1110"][0] == "SP27"


def test_profile_change_updates_field_with_entry_limits() -> None:  # US-7.3
    profile = apply_profile_change(make_profile(), ProfileChange(field="credit_max", value=16))
    assert profile.credit_max == 16
    with pytest.raises(PlannerInputError, match="credit_max"):
        apply_profile_change(make_profile(), ProfileChange(field="credit_max", value=40))


def test_profile_confirm_course_item_counts_everywhere() -> None:  # FR-1.9.3
    profile = apply_profile_change(
        make_profile(), ProfileChange(field="confirm_items", course="CS 3110", items=("CS 2800",))
    )
    assert "CS 2800" in profile.taken()


def test_profile_confirm_clause_item_is_course_specific() -> None:  # FR-1.9.4
    profile = apply_profile_change(
        make_profile(),
        ProfileChange(field="confirm_items", course="CS 4780", items=("cs4780-equiv",)),
    )
    assert profile.confirmed.clauses_for("CS 4780") == {"cs4780-equiv"}
    assert profile.confirmed.clauses_for("CS 3110") == frozenset()


def test_profile_unconfirm_removes_items() -> None:  # FR-1.9.7
    start = make_profile()
    confirmed = apply_profile_change(
        start,
        ProfileChange(field="confirm_items", course="CS 4780", items=("cs4780-equiv", "MATH 2940")),
    )
    back = apply_profile_change(
        confirmed,
        ProfileChange(
            field="unconfirm_items", course="CS 4780", items=("cs4780-equiv", "MATH 2940")
        ),
    )
    assert back == start


def test_profile_confirm_requires_course() -> None:
    with pytest.raises(PlannerInputError):
        apply_profile_change(make_profile(), ProfileChange(field="confirm_items", items=("x",)))
