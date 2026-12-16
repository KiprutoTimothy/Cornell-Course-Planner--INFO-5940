"""Example-based tests for C12 (technical environment Example 3, US-5.1, US-5.2, FR-5.11)."""

import pytest
from pydantic import ValidationError

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Status,
    StoredRule,
    evaluate,
    evaluate_stored,
)

TEXT = "CS 2110 and (MATH 1920 or MATH 2220)."
RULE = AllOf(
    items=[
        CourseReq(code="CS 2110"),
        AnyOf(items=[CourseReq(code="MATH 1920"), CourseReq(code="MATH 2220")]),
    ]
)
POI_TEXT = "CS 2110 or permission of instructor."
POI_RULE = AnyOf(
    items=[
        CourseReq(code="CS 2110"),
        ReviewFlag(reason="permission of instructor", clause_id="permission-of-instructor"),
    ]
)


def test_evaluate_met_when_one_or_branch_taken() -> None:
    verdict = evaluate(RULE, frozenset({"CS 2110", "MATH 2220"}), TEXT)
    assert verdict.status is Status.MET
    assert verdict.original_text == TEXT


def test_evaluate_not_met_lists_missing_course() -> None:
    verdict = evaluate(RULE, frozenset({"MATH 1920"}), TEXT)
    assert verdict.status is Status.NOT_MET
    assert verdict.missing == frozenset({"CS 2110"})


def test_evaluate_not_met_picks_smallest_then_alphabetical_branch() -> None:
    verdict = evaluate(RULE, frozenset(), TEXT)
    assert verdict.missing == frozenset({"CS 2110", "MATH 1920"})


def test_evaluate_unverified_parse_needs_review_whatever_is_taken() -> None:
    verdict = evaluate(RULE, frozenset({"CS 2110", "MATH 1920"}), TEXT, verified=False)
    assert verdict.status is Status.NEEDS_REVIEW
    assert verdict.reasons == ("unverified parse",)
    assert verdict.original_text == TEXT


def test_evaluate_no_rule_is_met() -> None:
    assert evaluate(None, frozenset(), "").status is Status.MET


def test_evaluate_clause_gives_needs_review_with_clause_text() -> None:
    verdict = evaluate(POI_RULE, frozenset(), POI_TEXT)
    assert verdict.status is Status.NEEDS_REVIEW
    assert verdict.reasons == ("permission of instructor",)


def test_confirmed_clause_gives_student_confirmed_met() -> None:
    confirmed = frozenset({"permission-of-instructor"})
    verdict = evaluate(POI_RULE, frozenset(), POI_TEXT, confirmed_clauses=confirmed)
    assert verdict.status is Status.MET
    assert verdict.student_confirmed


def test_course_branch_is_preferred_over_confirmed_clause() -> None:
    confirmed = frozenset({"permission-of-instructor"})
    verdict = evaluate(POI_RULE, frozenset({"CS 2110"}), POI_TEXT, confirmed_clauses=confirmed)
    assert verdict.status is Status.MET
    assert not verdict.student_confirmed


def test_not_met_wins_over_needs_review_in_all_of() -> None:
    rule = AllOf(
        items=[
            CourseReq(code="AEM 2100"),
            ReviewFlag(reason="or equivalent", clause_id="or-equivalent"),
        ]
    )
    verdict = evaluate(rule, frozenset(), "AEM 2100 and equivalent")
    assert verdict.status is Status.NOT_MET
    assert verdict.missing == frozenset({"AEM 2100"})


def test_reasons_are_listed_once() -> None:
    eq = ReviewFlag(reason="or equivalent", clause_id="or-equivalent")
    eq2 = ReviewFlag(reason="or equivalent", clause_id="or-equivalent-2")
    rule = AllOf(
        items=[
            AnyOf(items=[CourseReq(code="INFO 2950"), eq]),
            AnyOf(items=[CourseReq(code="CS 1110"), eq2]),
        ]
    )
    verdict = evaluate(rule, frozenset(), "INFO 2950 or equivalent, CS 1110 or equivalent")
    assert verdict.status is Status.NEEDS_REVIEW
    assert verdict.reasons == ("or equivalent",)


def test_assumptions_are_returned_with_the_verdict() -> None:
    notes = ("Default reading used",)
    assert evaluate(RULE, frozenset(), TEXT, assumptions=notes).assumptions == notes
    assert evaluate(RULE, frozenset(), TEXT, verified=False, assumptions=notes).assumptions == notes


def test_evaluate_stored_passes_every_stored_field() -> None:
    stored = StoredRule(
        course="CS 3110",
        kind="prerequisite",
        original_text=POI_TEXT,
        rule=POI_RULE,
        verified=True,
        method="pattern",
        assumptions=("note",),
    )
    confirmed = frozenset({"permission-of-instructor"})
    verdict = evaluate_stored(stored, frozenset(), confirmed)
    assert verdict.status is Status.MET
    assert verdict.student_confirmed
    assert verdict.assumptions == ("note",)
    assert verdict.original_text == POI_TEXT


def test_evaluate_stored_without_rule_is_met() -> None:
    assert evaluate_stored(None, frozenset()).status is Status.MET


def test_clause_ids_never_look_like_course_codes() -> None:
    with pytest.raises(ValidationError):
        ReviewFlag(reason="x", clause_id="CS 2110")
