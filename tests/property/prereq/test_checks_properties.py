"""Property-based tests for C11 (P-C11-1 to P-C11-4, business-logic-model.md section 9)."""

import random

from hypothesis import assume, given
from hypothesis import strategies as st

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    check_llm_parse,
    codes_in_rule,
    format_rule,
    simplify,
)
from tests.support.prereq_strategies import LOADED, rules, shuffle


def everything_exists(_: str) -> bool:
    return True


def drop(rule: Rule, code: str) -> Rule | None:
    """The rule without every occurrence of `code`, or None if nothing is left."""
    if isinstance(rule, CourseReq):
        return None if rule.code == code else rule
    if isinstance(rule, ReviewFlag):
        return rule
    items = [kept for item in rule.items if (kept := drop(item, code)) is not None]
    if not items:
        return None
    return AllOf(items=items) if isinstance(rule, AllOf) else AnyOf(items=items)


@given(rule=rules().map(simplify))
def test_p_c11_1_identical_parses_of_the_formatted_text_are_verified(rule: Rule) -> None:
    result = check_llm_parse(format_rule(rule), rule, rule, LOADED, everything_exists)
    assert result.verified, result.failed_checks


@given(rule=rules().map(simplify), pick=st.integers(min_value=0, max_value=20))
def test_p_c11_2_dropping_a_course_fails_the_cross_check(rule: Rule, pick: int) -> None:
    codes = codes_in_rule(rule)
    assume(codes)
    smaller = drop(rule, codes[pick % len(codes)])
    assume(smaller is not None)
    assert smaller is not None
    result = check_llm_parse(format_rule(rule), smaller, smaller, LOADED, everything_exists)
    assert "codes_match_text" in result.failed_checks
    assert not result.verified


@given(rule=rules().map(simplify), rnd=st.randoms(use_true_random=False))
def test_p_c11_3_agreement_ignores_order_but_not_meaning(rule: Rule, rnd: random.Random) -> None:
    text = format_rule(rule)
    shuffled = check_llm_parse(text, rule, shuffle(rule, rnd), LOADED, everything_exists)
    assert "two_parse_agreement" not in shuffled.failed_checks
    assume(isinstance(rule, AllOf | AnyOf))
    assert isinstance(rule, AllOf | AnyOf)
    flipped: Rule = AnyOf(items=rule.items) if isinstance(rule, AllOf) else AllOf(items=rule.items)
    result = check_llm_parse(text, rule, flipped, LOADED, everything_exists)
    assert "two_parse_agreement" in result.failed_checks


@given(first=rules(), second=rules(), text=st.text(max_size=80), exists=st.booleans())
def test_p_c11_4_verified_exactly_when_no_check_failed(
    first: Rule, second: Rule, text: str, exists: bool
) -> None:
    result = check_llm_parse(text, first, second, LOADED, lambda _: exists)
    assert result.verified == (result.failed_checks == ())
