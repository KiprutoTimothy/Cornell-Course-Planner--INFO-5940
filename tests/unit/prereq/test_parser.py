"""Example-based tests for C10 (FR-5.2, FR-5.6, BR-PAT, BR-COD, US-5.1, US-10.1)."""

import pytest

from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    clauses_in_rule,
    format_rule,
    logic_key,
    parse_pattern,
    parse_simple,
    pattern_stored_rule,
)


def c(code: str) -> CourseReq:
    return CourseReq(code=code)


POI = ReviewFlag(reason="permission of instructor", clause_id="permission-of-instructor")
EQUIV = ReviewFlag(reason="or equivalent", clause_id="or-equivalent")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("CS 2110", c("CS 2110")),
        ("CS 2110.", c("CS 2110")),
        ("Prerequisite: CS 2110.", c("CS 2110")),
        ("CS2110", c("CS 2110")),
        ("CS 1110 or CS 1112", AnyOf(items=[c("CS 1110"), c("CS 1112")])),
        ("CS 2110 and CS 2800", AllOf(items=[c("CS 2110"), c("CS 2800")])),
        ("CS 2110, CS 2800", AllOf(items=[c("CS 2110"), c("CS 2800")])),
        ("CS 2110; MATH 2940", AllOf(items=[c("CS 2110"), c("MATH 2940")])),
        (
            "CS 2110 and (MATH 1920 or MATH 2220).",
            AllOf(items=[c("CS 2110"), AnyOf(items=[c("MATH 1920"), c("MATH 2220")])]),
        ),
        ("MATH 1110 or 1910", AnyOf(items=[c("MATH 1110"), c("MATH 1910")])),
        ("CS 2110/ENGRD 2110", AnyOf(items=[c("CS 2110"), c("ENGRD 2110")])),
        ("CS 2110 or permission of instructor", AnyOf(items=[c("CS 2110"), POI])),
        ("INFO 2950 or equivalent", AnyOf(items=[c("INFO 2950"), EQUIV])),
        (
            "Permission of instructor.",
            ReviewFlag(reason="Permission of instructor", clause_id="permission-of-instructor"),
        ),
    ],
)
def test_parse_known_patterns(text: str, expected: Rule) -> None:
    parsed = parse_pattern(text)
    assert parsed is not None
    assert logic_key(parsed.rule) == logic_key(expected)
    assert parsed.assumptions == ()


def test_serial_list_reads_as_one_or_list() -> None:
    parsed = parse_pattern("Prerequisite: CS 1110, CS 1112, or CS 1133.")
    assert parsed is not None
    assert format_rule(parsed.rule) == "CS 1110 or CS 1112 or CS 1133"
    assert parsed.assumptions == ()


def test_serial_and_list() -> None:
    parsed = parse_pattern("CS 2110, CS 2800, and MATH 1920")
    assert parsed is not None
    assert format_rule(parsed.rule) == "CS 2110 and CS 2800 and MATH 1920"


def test_and_binds_tighter_than_or_and_notes_the_assumption() -> None:
    # README example: grouping unclear in the catalog text (FR-5.6, US-5.1).
    parsed = parse_pattern("CS 1110 or CS 1112 and INFO 1300.")
    assert parsed is not None
    assert format_rule(parsed.rule) == "CS 1110 or (CS 1112 and INFO 1300)"
    assert len(parsed.assumptions) == 1
    assert "FR-5.6" in parsed.assumptions[0]
    assert parsed.assumptions[0].endswith("Read as: CS 1110 or (CS 1112 and INFO 1300)")


def test_commas_separate_required_groups() -> None:
    parsed = parse_pattern("INFO 2950 or equivalent, AEM 2100, CS 1110.")
    assert parsed is not None
    expected = AllOf(items=[AnyOf(items=[c("INFO 2950"), EQUIV]), c("AEM 2100"), c("CS 1110")])
    assert logic_key(parsed.rule) == logic_key(expected)
    assert parsed.assumptions  # comma AND mixed with "or"


def test_leading_or_joins_everything_before() -> None:
    parsed = parse_pattern("CS 2110 and MATH 2940, or permission of the instructor.")
    assert parsed is not None
    assert format_rule(parsed.rule) == "(CS 2110 and MATH 2940) or permission of the instructor"


def test_parentheses_remove_the_assumption() -> None:
    parsed = parse_pattern("(CS 1110 or CS 1112) and INFO 1300")
    assert parsed is not None
    assert parsed.assumptions == ()


def test_clause_ids_are_unique_within_a_rule() -> None:
    parsed = parse_pattern("(INFO 2950 or equivalent) and (CS 1110 or equivalent)")
    assert parsed is not None
    ids = [flag.clause_id for flag in clauses_in_rule(parsed.rule)]
    assert ids == ["or-equivalent", "or-equivalent-2"]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "CS 2110 and a course in linear algebra, or permission of instructor",
        "Recommended prerequisite for programmers: CS 2110, or permission of instructor.",
        "Prerequisite: CS 2110. Corequisite: CS 2112.",
        "CS 2110. MATH 2940.",
        "Junior standing",
        "Fall 2025",
        "2110 or CS 1110",
        "CS 2110 (MATH 1920)",
        "or CS 2110",
        "CS 2110 or",
        "(CS 2110 and MATH 1920",
        "CS 2110 and MATH 1920)",
        "CS 2110 andor CS 2800",
        "CS 2110 and/or CS 2800",
        "CS 2110 or ((((((((((CS 1110))))))))))",
        "CS " + "2110 or CS " * 100 + "2110",
    ],
)
def test_text_outside_the_grammar_goes_to_the_llm(text: str) -> None:
    assert parse_pattern(text) is None
    assert parse_simple(text) is None


def test_parse_simple_returns_the_rule() -> None:
    assert parse_simple("CS 2110") == c("CS 2110")


def test_pattern_stored_rule() -> None:
    stored = pattern_stored_rule("CS 3110", "prerequisite", "CS 1110 or CS 1112 and INFO 1300.")
    assert stored is not None
    assert stored.verified
    assert stored.method == "pattern"
    assert stored.original_text == "CS 1110 or CS 1112 and INFO 1300."
    assert stored.assumptions
    assert pattern_stored_rule("CS 3110", "prerequisite", "Junior standing") is None
