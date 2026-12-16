"""Property-based tests for C12 (P-C12-1 to P-C12-7; technical environment PBT list)."""

from hypothesis import given
from hypothesis import strategies as st

from course_planner.prereq import (
    AllOf,
    CourseReq,
    ReviewFlag,
    Rule,
    Status,
    evaluate,
)
from tests.support.prereq_strategies import confirmations, mentioned, rules, small_codes

# Small code pool so taken sets and rules overlap often (PBT-07).
ev_rules = rules(codes=small_codes)
taken_sets = st.frozensets(small_codes, max_size=6)


def truth(rule: Rule, taken: frozenset[str], confirmed: frozenset[str], unknown: bool) -> bool:
    """Plain boolean reading; unconfirmed clauses take the value `unknown`."""
    if isinstance(rule, CourseReq):
        return rule.code in taken
    if isinstance(rule, ReviewFlag):
        return rule.clause_id in confirmed or unknown
    values = [truth(item, taken, confirmed, unknown) for item in rule.items]
    return all(values) if isinstance(rule, AllOf) else any(values)


def oracle(rule: Rule, taken: frozenset[str], confirmed: frozenset[str]) -> Status:
    """Met if true even when every open clause is false; Not met if false even when every
    open clause is true; otherwise Needs review (three-valued AND / OR)."""
    if truth(rule, taken, confirmed, unknown=False):
        return Status.MET
    if not truth(rule, taken, confirmed, unknown=True):
        return Status.NOT_MET
    return Status.NEEDS_REVIEW


@given(rule=ev_rules)
def test_p_c12_1_taking_every_named_course_is_never_not_met(rule: Rule) -> None:
    assert evaluate(rule, mentioned(rule), "text").status is not Status.NOT_MET


@given(rule=ev_rules, taken=taken_sets)
def test_p_c12_2_missing_courses_are_named_and_not_taken(rule: Rule, taken: frozenset[str]) -> None:
    verdict = evaluate(rule, taken, "text")
    assert verdict.missing <= mentioned(rule)
    assert verdict.missing.isdisjoint(taken)
    assert (verdict.status is Status.NOT_MET) == bool(verdict.missing)


@given(rule=ev_rules, taken=taken_sets, extra=taken_sets)
def test_p_c12_3_more_courses_never_turn_met_into_not_met(
    rule: Rule, taken: frozenset[str], extra: frozenset[str]
) -> None:
    if evaluate(rule, taken, "text").status is Status.MET:
        assert evaluate(rule, taken | extra, "text").status is Status.MET


@given(rule=ev_rules, taken=taken_sets, confirmed=confirmations)
def test_p_c12_4_confirming_clauses_never_breaks_met(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    if evaluate(rule, taken, "text").status is Status.MET:
        assert evaluate(rule, taken, "text", confirmed_clauses=confirmed).status is Status.MET


@given(rule=ev_rules, taken=taken_sets, confirmed=confirmations)
def test_p_c12_5_student_confirmed_only_with_confirmations_and_only_on_met(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    assert not evaluate(rule, taken, "text").student_confirmed
    verdict = evaluate(rule, taken, "text", confirmed_clauses=confirmed)
    if verdict.student_confirmed:
        assert verdict.status is Status.MET


@given(
    rule=st.none() | ev_rules,
    taken=taken_sets,
    confirmed=confirmations,
    text=st.text(max_size=60),
    notes=st.lists(st.text(max_size=20), max_size=2).map(tuple),
)
def test_p_c12_6_unverified_needs_review_and_text_always_returned(
    rule: Rule | None,
    taken: frozenset[str],
    confirmed: frozenset[str],
    text: str,
    notes: tuple[str, ...],
) -> None:
    unverified = evaluate(rule, taken, text, False, confirmed, notes)
    assert unverified.status is Status.NEEDS_REVIEW
    assert unverified.reasons == ("unverified parse",)
    verified = evaluate(rule, taken, text, True, confirmed, notes)
    for verdict in (unverified, verified):
        assert verdict.original_text == text
        assert verdict.assumptions == notes


@given(rule=ev_rules, taken=taken_sets, confirmed=confirmations)
def test_p_c12_7_status_matches_three_valued_oracle(
    rule: Rule, taken: frozenset[str], confirmed: frozenset[str]
) -> None:
    verdict = evaluate(rule, taken, "text", confirmed_clauses=confirmed)
    assert verdict.status is oracle(rule, taken, confirmed)
    assert verdict == evaluate(rule, taken, "text", confirmed_clauses=confirmed)  # deterministic
