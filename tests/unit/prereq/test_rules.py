"""Example-based tests for C9 helpers and the shared code scanner (BR-COD, BR-CLA)."""

import pytest

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    assign_clause_ids,
    canonical,
    codes_in_rule,
    codes_in_text,
    format_rule,
    is_clause_id,
    logic_key,
    simplify,
)
from course_planner.prereq.codes import clause_key, clause_slug


def c(code: str) -> CourseReq:
    return CourseReq(code=code)


@pytest.mark.parametrize(
    ("text", "codes"),
    [
        ("CS 2110 and MATH 1920", ("CS 2110", "MATH 1920")),
        ("CS2110", ("CS 2110",)),
        ("MATH 1110, 1120, or 1910", ("MATH 1110", "MATH 1120", "MATH 1910")),
        ("CS 2110/ENGRD 2110", ("CS 2110", "ENGRD 2110")),
        ("Offered Fall 2025 after CS 1110", ("CS 1110",)),
        ("CS 1110 offered in 2025", ("CS 1110",)),
        ("CS 2110 or CS 2110", ("CS 2110",)),
        ("no codes here", ()),
        ("ABCDEF 1234 and 12345", ()),
    ],
)
def test_codes_in_text(text: str, codes: tuple[str, ...]) -> None:
    assert codes_in_text(text) == codes


@pytest.mark.parametrize(
    ("reason", "slug"),
    [
        ("permission of instructor", "permission-of-instructor"),
        ("Or Equivalent", "or-equivalent"),
        ("A course in linear algebra!", "a-course-in-linear-algebra"),
        ("!!!", "clause"),
        ("x" * 60, "x" * 48),
        ("word " * 20, "-".join(["word"] * 9)),
    ],
)
def test_clause_slug(reason: str, slug: str) -> None:
    assert clause_slug(reason) == slug
    assert is_clause_id(slug)


def test_clause_key_ignores_leading_or_articles_and_case() -> None:
    assert clause_key("or its equivalent") == clause_key("Equivalent") == "equivalent"
    assert clause_key("Consent of the instructor.") == "consent of instructor"


def test_simplify_flattens_unwraps_and_dedupes_in_order() -> None:
    rule = AllOf(items=[AllOf(items=[c("B"), c("A")]), AnyOf(items=[c("C")]), c("B")])
    assert simplify(rule) == AllOf(items=[c("B"), c("A"), c("C")])


def test_canonical_sorts() -> None:
    assert canonical(AnyOf(items=[c("B"), c("A")])) == AnyOf(items=[c("A"), c("B")])


def test_logic_key_ignores_clause_ids() -> None:
    one = AnyOf(items=[c("A"), ReviewFlag(reason="or equivalent", clause_id="x")])
    two = AnyOf(items=[ReviewFlag(reason="Equivalent", clause_id="y"), c("A")])
    assert logic_key(one) == logic_key(two)


def test_assign_clause_ids_numbers_repeats() -> None:
    eq = ReviewFlag(reason="or equivalent", clause_id="tmp")
    rule = assign_clause_ids(AllOf(items=[eq, AnyOf(items=[c("A"), eq]), eq]))
    ids = [f.clause_id for f in rule.items if isinstance(f, ReviewFlag)]  # type: ignore[union-attr]
    assert ids == ["or-equivalent", "or-equivalent-3"]


def test_format_rule_parenthesizes_nested_groups() -> None:
    rule = AllOf(items=[AnyOf(items=[c("CS 1110"), c("CS 1112")]), c("MATH 1920")])
    assert format_rule(rule) == "(CS 1110 or CS 1112) and MATH 1920"
    single = AllOf(items=[AnyOf(items=[AllOf(items=[c("A"), c("B")])]), c("C")])
    assert format_rule(single) == "(A and B) and C"
    assert (
        format_rule(ReviewFlag(reason="or equivalent", clause_id="or-equivalent")) == "equivalent"
    )


def test_codes_in_rule_order_and_none() -> None:
    assert codes_in_rule(AllOf(items=[c("B"), c("A"), c("B")])) == ("B", "A")
    assert codes_in_rule(None) == ()
