"""Example-based tests for C11 (FR-5.3, BR-CHK, US-10.1, US-5.2)."""

from course_planner.prereq import (
    CHECK_NAMES,
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    check_llm_parse,
    is_clause_id,
)

TEXT = "CS 2110 and a course in linear algebra, or permission of instructor."
CATALOG = frozenset({"CS 2110", "CS 1110", "MATH 2940"})
LOADED = frozenset({"CS", "MATH", "INFO"})


def has(code: str) -> bool:
    return code in CATALOG


def good_parse() -> AnyOf:
    return AnyOf(
        items=[
            AllOf(
                items=[
                    CourseReq(code="CS 2110"),
                    ReviewFlag(reason="a course in linear algebra", clause_id="la"),
                ]
            ),
            ReviewFlag(reason="permission of instructor", clause_id="poi"),
        ]
    )


def test_two_agreeing_parses_are_verified() -> None:
    result = check_llm_parse(TEXT, good_parse(), good_parse(), LOADED, has)
    assert result.verified
    assert result.failed_checks == ()


def test_shuffled_second_parse_still_agrees() -> None:
    first = good_parse()
    second = AnyOf(items=list(reversed(first.items)))
    assert check_llm_parse(TEXT, first, second, LOADED, has).verified


def test_stored_rule_gets_clause_ids_from_its_text() -> None:
    result = check_llm_parse(TEXT, good_parse(), good_parse(), LOADED, has)
    flags = [item for item in result.rule.items if isinstance(item, ReviewFlag)]  # type: ignore[union-attr]
    assert flags[0].clause_id == "permission-of-instructor"
    assert all(is_clause_id(flag.clause_id) for flag in flags)


def test_missing_code_fails_cross_check() -> None:
    first = AnyOf(
        items=[
            ReviewFlag(reason="a course in linear algebra", clause_id="la"),
            ReviewFlag(reason="permission of instructor", clause_id="poi"),
        ]
    )
    result = check_llm_parse(TEXT, first, first, LOADED, has)
    assert not result.verified
    assert "codes_match_text" in result.failed_checks


def test_invented_code_fails_cross_check_and_catalog() -> None:
    first = AllOf(items=[good_parse(), CourseReq(code="CS 9999")])
    result = check_llm_parse(TEXT, first, first, LOADED, has)
    assert result.failed_checks[:2] == ("codes_match_text", "codes_in_catalog")


def test_code_from_unloaded_subject_is_not_looked_up() -> None:
    text = "PHYS 1112 or permission of instructor"
    rule = AnyOf(
        items=[
            CourseReq(code="PHYS 1112"),
            ReviewFlag(reason="permission of instructor", clause_id="poi"),
        ]
    )
    assert check_llm_parse(text, rule, rule, LOADED, has).verified


def test_malformed_code_fails_format() -> None:
    rule = CourseReq(code="cs2110")
    result = check_llm_parse("cs2110", rule, rule, LOADED, has)
    assert result.failed_checks[0] == "code_format"


def test_missing_keyword_clause_fails() -> None:
    first = AllOf(
        items=[
            CourseReq(code="CS 2110"),
            ReviewFlag(reason="a course in linear algebra", clause_id="la"),
        ]
    )
    result = check_llm_parse(TEXT, first, first, LOADED, has)
    assert "keyword_flags" in result.failed_checks


def test_or_text_without_any_group_fails_grouping() -> None:
    text = "CS 2110 or CS 1110"
    first = AllOf(items=[CourseReq(code="CS 2110"), CourseReq(code="CS 1110")])
    result = check_llm_parse(text, first, first, LOADED, has)
    assert result.failed_checks == ("grouping",)


def test_and_text_without_all_group_fails_grouping() -> None:
    text = "CS 2110 and CS 1110"
    first = AnyOf(items=[CourseReq(code="CS 2110"), CourseReq(code="CS 1110")])
    assert check_llm_parse(text, first, first, LOADED, has).failed_checks == ("grouping",)


def test_disagreeing_parses_fail() -> None:
    second = AllOf(
        items=[
            CourseReq(code="CS 2110"),
            AnyOf(
                items=[
                    ReviewFlag(reason="a course in linear algebra", clause_id="la"),
                    ReviewFlag(reason="permission of instructor", clause_id="poi"),
                ]
            ),
        ]
    )
    result = check_llm_parse(TEXT, good_parse(), second, LOADED, has)
    assert result.failed_checks == ("two_parse_agreement",)


def test_clause_ids_do_not_matter_for_agreement() -> None:
    second = good_parse().model_copy(deep=True)
    flag = second.items[1]
    assert isinstance(flag, ReviewFlag)
    second.items[1] = ReviewFlag(reason="Permission of Instructor", clause_id="other-id")
    assert check_llm_parse(TEXT, good_parse(), second, LOADED, has).verified


def test_check_names_are_stable() -> None:
    assert CHECK_NAMES == (
        "code_format",
        "codes_match_text",
        "codes_in_catalog",
        "keyword_flags",
        "grouping",
        "two_parse_agreement",
    )
