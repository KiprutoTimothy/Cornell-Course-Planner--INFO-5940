import pytest

from course_planner.catalog.codes import (
    InvalidCourseCodeError,
    course_level,
    extract_codes,
    normalize_course_code,
    normalize_course_codes,
)


def test_normalizes_pasted_codes() -> None:
    assert normalize_course_codes("cs1110, CS  2110, info 2950") == [
        "CS 1110",
        "CS 2110",
        "INFO 2950",
    ]


@pytest.mark.parametrize("raw", ["1234", "C 111", "TOOLONGSUB 1110", "CS-11"])
def test_rejects_invalid_codes(raw: str) -> None:
    with pytest.raises(InvalidCourseCodeError):
        normalize_course_code(raw)


def test_extract_codes_keeps_order_and_deduplicates() -> None:
    assert extract_codes("Take CS 2110, then MATH2940, and CS 2110.") == [
        "CS 2110",
        "MATH 2940",
    ]


def test_course_level() -> None:
    assert course_level("CS 4780") == 4000
